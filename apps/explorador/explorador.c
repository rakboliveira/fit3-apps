/* SPDX-License-Identifier: Apache-2.0 */
/* apps/explorador/explorador.c: sensor explorer for the Galaxy Fit3 (SM-R390, firmware R390XXU0AZA3 only), to be installed as an .f3x file.
 *
 * A list of the band's sensors; tap one to see its live values, the rate at which they arrive and a moving plot. "Gravar" collects raw records in RAM and writes ONE file of at most
 * 4 KB when it is full or stopped: /user/expNN.bin, NN = the sensor number (99 = light). Read it on the PC with explorador_leitor.py.
 *
 * Sensor service of the firmware (found by reading the stock code, see the notes of the same date):
 *   0x2c0f036c  listen(id, cb)     0 = ok; opens the sensor in the sensor hub
 *   0x2c0f03f0  unlisten(id, cb)   closes it
 * The hub counts the users of each sensor, and the firmware answers "ok" to an unlisten that matches nothing and still lowers that count: so this app calls unlisten EXACTLY ONCE for each
 * listen that returned 0, never otherwise. An extra call would take a sensor away from the band's own step counter or heart-rate monitor.
 * Sensor 14 (wrist raise) is left out on purpose: the stock firmware listens to it through the same door, and leaving the app would switch off "raise to wake" until a restart.
 * The app never changes a sensor's rate or mode: those are shared with the band's own functions.
 * Light is not a hub sensor. The stock code keeps the last reading, in lux, at 0x200f9b14; the app only reads that word.
 *
 * The callback runs on the sensor task: it only copies words. An app has no writable globals, so the pointer it needs is a `const volatile` word in the image, which lives in RAM
 * (this is why the app works as .f3x only, not built into the flash image).
 * The sensor rules, the numbers, the file write and the list widgets come from lib/ (f3_sensor.h, f3_num.h, f3_file.h, f3_ui.h). */
#include "ui.h"
#include "f3_sensor.h"
#include "f3_num.h"
#include "f3_file.h"
#include "f3_ui.h"

#define LIGHT_ID 99

/* how the first words of a record are shown */
enum { K_XYZ, K_BARO, K_INT, K_INT2, K_HRV, K_BYTE, K_LUX };
typedef struct {
    char name[16];                                               /* in the list */
    char sub[20];                                                /* under the name */
    u8 id, kind, len, nkeep;                                     /* sensor number; display; bytes of one record; words of each record kept in the long part of the file (0 = whole records only) */
    u8 keep[4];                                                  /* which words */
} Sensor;
#define NSENS 12
static const Sensor SENS[NSENS] = {
    { "Batimentos",   "BPM pronto",         6,  K_INT,  24, 0, { 0 } },
    { "Pulso bruto",  "sinal optico",       9,  K_INT2, 48, 2, { 0, 6 } },
    { "Var. cardiaca", "intervalos",        8,  K_HRV,  32, 0, { 0 } },
    { "Oxigenio",     "SpO2 pronto",        7,  K_INT,  32, 0, { 0 } },
    { "Oxig. bruto",  "sinal optico",       11, K_INT2, 48, 2, { 0, 6 } },
    { "Acelerometro", "X Y Z  m/s2",        0,  K_XYZ,  32, 3, { 0, 1, 2 } },
    { "Giroscopio",   "X Y Z",              1,  K_XYZ,  32, 3, { 0, 1, 2 } },
    { "Barometro",    "pressao e temp.",    3,  K_BARO, 16, 2, { 0, 1 } },
    { "Luz",          "lux do sistema",     LIGHT_ID, K_LUX, 4, 1, { 0 } },
    { "No pulso",     "uso detectado",      10, K_BYTE, 1,  0, { 0 } },
    { "Uso bruto",    "sinal optico",       12, K_INT,  24, 1, { 0 } },
    { "Sobre",        "versao e avisos",    0xff, 0,    0,  0, { 0 } },
};

/* ---- the file: 32-byte header, nfull x (u32 ms + the record rounded up to whole words), ncomp x (u32 ms + nkeep words) ---- */
#define FILE_MAGIC 0x31505845u                                   /* "EXP1" */
#define FILE_MAX F3_FILE_MAX                                     /* one write of about 4 KB is what others have done on a real band */
#define NFULL 12                                                 /* whole records at the start, when a short form follows */
typedef struct {
    u32 magic; u8 id, len, nkeep, keep[4], version; u16 nfull, ncomp; u32 t_start, t_end, seen; u32 reserved;
} RecHeader;
typedef char header_is_32[sizeof(RecHeader) == 32 ? 1 : -1];

#define RING 64                                                  /* the plot: 64 dots, 4 px apart */
#define PLOT_Y 184
#define REC_OFF 0
#define REC_ON 1
#define REC_FULL 2
typedef struct {                                                 /* shared with the sensor task */
    volatile u32 n, t_last;                                      /* records received; when the last one came */
    volatile u32 last[12];                                       /* the last record */
    volatile u32 ring[RING];                                     /* word 0 of the last records */
    volatile u32 rec, used, nfull, ncomp, seen0;
    u32 id, len, words, nkeep, full_max;
    u8 keep[4];
    volatile u32 busy;                                           /* the sensor task is inside the callback */
    u32 pending;                                                 /* buf holds a recording not saved yet */
    u8 buf[FILE_MAX] __attribute__((aligned(4)));                /* part of the block, not allocated per recording: the sensor task may still be writing when the screen task stops it */
} Shared;

typedef struct {
    Shared sh;
    i32 cur;                                                     /* the open sensor, -1 = the list */
    SensorLink link;
    u8 failed, saved, about;
    u32 t_open, t_rate, n_rate, hz10, t_start, t_draw, t_lux;
    lv_obj_t *list, *page, *l_title, *l_v[3], *l_rate, *l_state, *bar[RING], *b_rec, *l_rec, *row[NSENS];
    i32 bar_h[RING];
    lv_timer_t *timer;
    char t_title[TXT_MAX], t_v[3][TXT_MAX], t_rate_s[TXT_MAX], t_state[TXT_MAX], t_rec[TXT_MAX];
} Exp;

/* ---- on the sensor task: store, nothing else ---- */
static void take(Shared *h, const u32 *w, u32 now) {
    u32 i, n = h->n;
    for (i = 0; i < h->words; i++) h->last[i] = w[i];
    h->ring[n % RING] = w[0]; h->t_last = now; h->n = n + 1;
    if (h->rec == REC_ON) {
        u32 whole = h->nfull < h->full_max, k = whole ? h->words : h->nkeep, need = 4 + 4 * k;
        if (!k || h->used + need > FILE_MAX) { h->rec = REC_FULL; return; }
        u32 *o = (u32 *)(h->buf + h->used);
        *o++ = now;
        if (whole) { for (i = 0; i < k; i++) *o++ = w[i]; h->nfull++; }
        else { for (i = 0; i < k; i++) *o++ = w[h->keep[i]]; h->ncomp++; }
        h->used += need;
    }
}
static void sensor_cb(const u8 *s) {
    Shared *h = (Shared *)MAILBOX;
    if (!h || s[0] != h->id) return;
    h->busy = 1;
    if (h->len == 1) { u32 b = s[8]; take(h, &b, lv_tick_get()); }
    else take(h, (const u32 *)(s + 8), lv_tick_get());
    h->busy = 0;
}

/* ---- numbers: milli(), puti(), putm() of lib/f3_num.h turn the bits of a float into text with integers ---- */

/* ---- opening and closing a sensor ---- */
static void sensor_close(Exp *s) { sensor_off(&s->link); }      /* unlisten only if our listen returned 0, and only once */
static void sensor_open(Exp *s) {
    const Sensor *d = &SENS[s->cur]; Shared *h = &s->sh;
    fill8(h, 0, sizeof *h);
    h->id = d->id; h->len = d->len; h->words = (d->len + 3u) / 4u; h->nkeep = d->nkeep; h->full_max = d->nkeep ? NFULL : 0xffffffffu;
    for (int i = 0; i < 4; i++) h->keep[i] = d->keep[i];
    s->failed = 0;
    if (d->id == LIGHT_ID) return;                               /* polled by the timer */
    if (sensor_on(&s->link, d->id, sensor_cb, h) != SENSOR_OK) s->failed = 1;   /* not in the hub, or the listen failed: nothing to close later */
}

/* ---- recording ---- */
static void rec_save(Exp *s) {
    Shared *h = &s->sh; char path[20], *p; RecHeader *f = (RecHeader *)h->buf; u32 n;
    h->rec = REC_OFF;
    if (!h->pending) return;
    h->pending = 0;
    if (h->nfull + h->ncomp) {
        fill8(f, 0, sizeof *f);
        f->magic = FILE_MAGIC; f->id = (u8)h->id; f->len = (u8)h->len; f->nkeep = (u8)h->nkeep; f->version = 1;
        for (int i = 0; i < 4; i++) f->keep[i] = h->keep[i];
        f->nfull = (u16)h->nfull; f->ncomp = (u16)h->ncomp; f->t_start = s->t_start; f->t_end = lv_tick_get(); f->seen = h->n - h->seen0;
        n = h->used;
        p = put(path, "/user/exp"); p = putn(p, h->id, 2); put(p, ".bin");
        s->saved = (u8)(file_save(path, h->buf, n) == FILE_OK ? 1 : 2);
    } else s->saved = 3;
    motor_once(s->saved == 1 ? 4 : 5, 1);
}
static void rec_start(Exp *s) {
    Shared *h = &s->sh;
    if (h->pending) return;
    h->pending = 1;
    h->used = sizeof(RecHeader); h->nfull = 0; h->ncomp = 0; h->seen0 = h->n; s->saved = 0; s->t_start = lv_tick_get();
    h->rec = REC_ON;
    motor_once(1, 1);
}

/* ---- the sensor page ---- */
static i32 plot_value(const Exp *s, u32 raw) { u8 k = SENS[s->cur].kind; return k == K_XYZ || k == K_BARO ? milli(raw) : (i32)raw; }
static void draw_plot(Exp *s) {
    Shared *h = &s->sh; u32 n = h->n, m = n < RING ? n : RING, i; i32 lo = 0, hi = 0, v;
    for (i = 0; i < m; i++) { v = plot_value(s, h->ring[(n - m + i) % RING]); if (!i || v < lo) lo = v; if (!i || v > hi) hi = v; }
    u32 span = (u32)hi - (u32)lo, div = span / 56u + 1u;          /* the plot is 60 px high: 3..59 */
    for (i = 0; i < RING; i++) {
        i32 y = 0;
        if (i >= RING - m) {
            v = plot_value(s, h->ring[(n - RING + i) % RING]);
            y = v < lo ? 3 : 3 + (i32)(((u32)v - (u32)lo) / div);  /* a record may have replaced the one measured above */
            if (y > 60) y = 60;
            if (!span) y = 30;
        }
        if (y == s->bar_h[i]) continue;
        s->bar_h[i] = y;
        if (!y) { lv_obj_add_flag(s->bar[i], FL_HIDDEN); continue; }
        lv_obj_set_pos(s->bar[i], (i32)i * 4, PLOT_Y + 60 - y); lv_obj_clear_flag(s->bar[i], FL_HIDDEN);
    }
}
static void draw_values(Exp *s) {
    const Sensor *d = &SENS[s->cur]; Shared *h = &s->sh; char b[3][TXT_MAX + 12], *p; u32 i;
    for (i = 0; i < 3; i++) b[i][0] = 0;
    if (h->n) switch (d->kind) {
    case K_XYZ: for (i = 0; i < 3; i++) { p = b[i]; *p++ = (char)('X' + i); p = put(p, "  "); putm(p, milli(h->last[i]), 2); } break;
    case K_BARO: p = putm(b[0], milli(h->last[0]), 2); put(p, " hPa"); p = putm(b[1], milli(h->last[1]), 1); put(p, " C"); break;
    case K_INT: p = puti(b[1], (i32)h->last[0]); if (d->id == 6) put(p, " bpm"); else if (d->id == 7) put(p, " %"); break;
    case K_INT2: puti(b[0], (i32)h->last[0]); puti(b[1], (i32)h->last[6]); break;
    case K_HRV: for (i = 0; i < 3; i++) { p = puti(b[i], (i32)h->last[2 * i]); p = put(p, "  "); puti(p, (i32)h->last[2 * i + 1]); } break;
    case K_BYTE: puti(b[1], (i32)h->last[0]); break;
    case K_LUX: p = puti(b[1], (i32)h->last[0]); put(p, " lux"); break;
    default: break;
    }
    for (i = 0; i < 3; i++) { b[i][TXT_MAX - 1] = 0; set_txt(s->l_v[i], s->t_v[i], b[i]); }
}
static void draw_page(Exp *s) {
    Shared *h = &s->sh; char b[TXT_MAX + 12], *p; u32 now = lv_tick_get();
    draw_values(s); draw_plot(s);
    p = putn(b, s->hz10 / 10, 1); p = put(p, "."); p = putn(p, s->hz10 % 10, 1); p = put(p, "/s   n "); putn(p, h->n, 1); b[TXT_MAX - 1] = 0;
    set_txt(s->l_rate, s->t_rate_s, b);
    if (h->rec != REC_OFF) { p = put(b, "Gravando "); p = putn(p, h->used * 100u / FILE_MAX, 1); put(p, "%"); }
    else if (s->failed) put(b, "Sensor indisponivel");
    else if (s->saved == 1) { p = put(b, "Salvo: exp"); p = putn(p, h->id, 2); put(p, ".bin"); }
    else if (s->saved == 2) put(b, "Erro ao salvar");
    else if (s->saved == 3) put(b, "Nada para gravar");
    else if (!h->n) put(b, now - s->t_open > 15000 ? "Nada ainda. Ajuste no pulso" : "Esperando leitura");
    else b[0] = 0;
    b[TXT_MAX - 1] = 0; set_txt(s->l_state, s->t_state, b);
    set_txt(s->l_rec, s->t_rec, h->rec != REC_OFF ? "Parar" : "Gravar");
    set_bg_color(s->b_rec, s->failed ? C_BTN_OFF : h->rec != REC_OFF ? C_WARN : C_BTN);
}
static void open_page(Exp *s, i32 i) {
    const Sensor *d = &SENS[i]; u32 now = lv_tick_get(); int k;
    s->cur = i; s->about = d->id == 0xff; s->saved = 0; s->failed = 0; s->hz10 = 0; s->t_open = s->t_rate = s->t_draw = now; s->n_rate = 0; s->t_lux = 0;
    lv_obj_add_flag(s->list, FL_HIDDEN); lv_obj_clear_flag(s->page, FL_HIDDEN);
    set_txt(s->l_title, s->t_title, d->name);
    for (k = 0; k < RING; k++) { s->bar_h[k] = 0; lv_obj_add_flag(s->bar[k], FL_HIDDEN); }
    if (s->about) {
        set_txt(s->l_v[0], s->t_v[0], "Versao 1"); set_txt(s->l_v[1], s->t_v[1], "Uso pessoal"); set_txt(s->l_v[2], s->t_v[2], "Nao e medico");
        set_txt(s->l_rate, s->t_rate_s, "Firmware AZA3"); set_txt(s->l_state, s->t_state, "/user/expNN.bin");
        lv_obj_add_flag(s->b_rec, FL_HIDDEN); return;
    }
    lv_obj_clear_flag(s->b_rec, FL_HIDDEN);
    sensor_open(s); draw_page(s);
}
static void close_page(Exp *s) {
    if (s->cur < 0) return;
    sensor_close(s);                                             /* first: nothing is written into the buffer after this */
    if (s->sh.pending) rec_save(s);
    s->cur = -1; s->about = 0;
    lv_obj_add_flag(s->page, FL_HIDDEN); lv_obj_clear_flag(s->list, FL_HIDDEN);
}

static void exp_click(lv_event_t *e) {
    Exp *s = (Exp *)lv_event_get_user_data(e); lv_obj_t *t = lv_event_get_target(e); i32 i;
    if (lv_event_get_code(e) != EV_CLICKED) return;
    if (s->cur < 0) { for (i = 0; i < NSENS; i++) if (t == s->row[i]) { motor_once(1, 1); open_page(s, i); return; } return; }
    if (t != s->b_rec || s->about || s->failed) return;
    if (s->sh.rec != REC_OFF) rec_save(s); else rec_start(s);
    draw_page(s);
}
static void exp_tick(lv_timer_t *t) {
    Exp *s = (Exp *)timer_user_data(t); Shared *h = &s->sh; u32 now = lv_tick_get(), dt;
    if (s->cur < 0 || s->about) return;
    keep_screen_on();
    if (h->id == LIGHT_ID && now - s->t_lux >= 200) { u32 v = LIGHT_LUX; s->t_lux = now; take(h, &v, now); }
    if (h->rec == REC_FULL) rec_save(s);
    dt = now - s->t_rate;
    if (dt >= 2000) { u32 c = h->n - s->n_rate; s->hz10 = (c * 10000u + dt / 2) / dt; s->n_rate += c; s->t_rate = now; }
    if (now - s->t_draw >= 200) { s->t_draw = now; draw_page(s); }
}

static void *exp_create(lv_obj_t *root) {
    Exp *s = (Exp *)app_malloc(sizeof(Exp)); int i;
    if (!s) return 0;
    fill8(s, 0, sizeof(Exp)); s->cur = -1; MAILBOX = 0;
    s->list = mk_scroll_page(root);
    mk_title(s->list, "Explorador");
    for (i = 0; i < NSENS; i++) s->row[i] = mk_row(s->list, i, SENS[i].name, SENS[i].sub, exp_click, s);
    mk_list_end(s->list, NSENS);                                  /* room below the last row */
    s->page = mk_page(root);
    s->l_title = mk_title(s->page, "");
    for (i = 0; i < 3; i++) s->l_v[i] = mk_text(s->page, 8, 48 + i * 42, 240, FT_NAME, C_WHITE, ALIGN_CENTER, "");
    /* dots straight on the page, with a radius: drawn the same by the watch and by the emulator (which leaves out square boxes) */
    for (i = 0; i < RING; i++) { s->bar[i] = mk_box(s->page, i * 4, PLOT_Y + 30, 4, 4, 2, C_A); lv_obj_add_flag(s->bar[i], FL_HIDDEN); }
    s->l_rate = mk_text(s->page, 0, 256, 256, FT_SMALL, C_MUTED, ALIGN_CENTER, "");
    s->l_state = mk_text(s->page, 0, 288, 256, FT_SMALL, C_WHITE, ALIGN_CENTER, "");
    s->b_rec = mk_pill(s->page, 48, 332, 160, "Gravar", &s->l_rec, exp_click, s);
    put(s->t_rec, "Gravar");
    lv_obj_add_flag(s->page, FL_HIDDEN);
    s->timer = lv_timer_create(exp_tick, 100, s);
    return s;
}
static int exp_back(void *st) { Exp *s = (Exp *)st; if (s->cur < 0) return 0; close_page(s); return 1; }
static void exp_destroy(void *st) {
    Exp *s = (Exp *)st;
    if (s->timer) lv_timer_del(s->timer);
    s->timer = 0; sensor_close(s); if (s->sh.pending) rec_save(s);
    if (!s->sh.busy) app_free(s);                                /* closed in the middle of a callback (the side key, very unlikely): rather lose the block than free it under the sensor task */
}
APP_EXPORT(explorador, "Explorador", 0, exp_create, exp_back, exp_destroy)
