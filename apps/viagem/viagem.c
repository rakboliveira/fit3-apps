/* SPDX-License-Identifier: Apache-2.0 */
/* apps/viagem/viagem.c: roteiro de viagem para a Galaxy Fit3 (SM-R390, firmware R390XXU0AZA3), instalado como .f3x.
 *
 * Só lê arquivos (e troca por '?' todo byte fora de ASCII 0x20..0x7a, que as fontes da pulseira não têm): /user/vg00.dat (índice: dias, fusos, chave da hora) e /user/vgNN.dat (um por dia, até 4 KB), gerados no PC por tools/viagem_export.py
 * (formato em docs/viagem.md). Não grava nada e não liga sensor nenhum.
 * Páginas: dias -> roteiro do dia -> detalhe do item; do roteiro, o minimapa (pontos já projetados em pixels pelo export, norte para cima); dos dias, os fusos.
 *
 * Hora: rtc_get_time(int out[9]) em 0x2c0cb8f4, lido no código do firmware (os chamadores zeram 36 bytes; out[2] minuto, out[3] hora, out[4] dia, out[5] mês 1..12,
 * out[6] ano completo). NUNCA rodou num relógio: só é chamada com "H|1" no índice, e um valor fora da faixa desliga a hora até fechar o app.
 * A hora lida é a local da pulseira; o fuso em que ela está vem do dia de hoje no roteiro e pode ser trocado na página de fusos (só na memória).
 *
 * Troca de página: o clique e o gesto só marcam a página pedida; o timer de 50 ms apaga e refaz a página (nunca se apaga um objeto dentro do próprio evento). */
#include "ui.h"
#include "f3_num.h"
#include "f3_file.h"
#include "f3_ui.h"

typedef signed char i8; typedef short i16;
#define rtc_get_time(out) F(0x2c0cb8f4, void, (i32 *))(out)
#define FT_TINY ROBOTO_MEDIUM(10)                                /* 20 px: números do mapa */
#define ALIGN_RIGHT 3
#define MAX_DAYS 40
#define MAX_ITEMS 40
#define MAX_PTS 24
#define MAX_Z 4
#define NONE 0xffff
#define MAP_X 12                                                 /* área do mapa: 232 x 232, como no export */
#define MAP_Y 44
#define MAP_S 232
#define PT_D 26
#define DOT_STEP 12
#define MAX_DOTS 60
#define TICK_MS 50
#define CLOCK_MS 1000
#define C_NEXT 0x1b28                                            /* linha do próximo item */

enum { P_DAYS, P_DAY, P_ITEM, P_MAP, P_ZONES, P_NONE };

typedef struct { const char *code, *name; i32 off; } Zone;
typedef struct { u32 date; u8 n, zone; const char *city, *title; } Day;
typedef struct { u16 t0, t1; i8 p; u8 approx; char kind; const char *title, *place, *note; } Item;
typedef struct { i16 x, y; u16 n; } Pt;

typedef struct {
    lv_obj_t *root, *list;
    lv_timer_t *timer;
    u8 page, want, hora, cfg_hora, nz, ndays, nit, npt, have_time, wz, day_ok;
    i8 cur, item, today, next;
    char *ibuf, *dbuf;                                           /* os arquivos lidos, cortados no lugar */
    const char *ierr, *derr, *scale_lab;
    Zone z[MAX_Z];
    Day d[MAX_DAYS];
    Item it[MAX_ITEMS];
    Pt pt[MAX_PTS];
    i32 scale_px;
    u32 t_clock, today_date;
    i32 now_min;                                                 /* hora local da pulseira, em minutos */
    lv_obj_t *rows[MAX_ITEMS + 1];
    lv_obj_t *l_time[MAX_Z], *l_sub[MAX_Z], *l_where, *l_date;
    char c_time[MAX_Z][TXT_MAX], c_sub[MAX_Z][TXT_MAX], c_where[TXT_MAX], c_date[TXT_MAX];
    char tmp[48];
} V;

/* ---------- texto ---------- */
/* copia até n caracteres (UTF-8 conta por caractere); mais longo: n-3 e "..." */
static char *clip(char *d, const char *s, int n) {
    int c = 0; const char *p = s;
    while (*p) { if (((u8)*p & 0xc0) != 0x80) c++; p++; }
    if (c <= n) return put(d, s);
    c = 0;
    while (*s) { if (((u8)*s & 0xc0) != 0x80) { if (c == n - 3) break; c++; } *d++ = *s++; }
    return put(d, "...");
}
static char *put_hm(char *b, u32 m) { b = putn(b, m / 60 % 24, 2); b = put(b, ":"); return putn(b, m % 60, 2); }
static char *put_date(char *b, u32 date) { b = putn(b, date % 100, 2); b = put(b, "/"); return putn(b, date / 100 % 100, 2); }
static char *put_span(char *b, const Item *t) {
    if (t->t0 != NONE) b = put_hm(b, t->t0);
    if (t->t1 != NONE) { b = put(b, t->t0 != NONE ? " - " : "ate "); b = put_hm(b, t->t1); }
    if (t->t0 == NONE && t->t1 == NONE) b = put(b, "sem horario");
    return b;
}

/* ---------- leitura ---------- */
static int split(char *line, char **f, int max) {
    int n = 1; f[0] = line;
    for (; *line; line++) if (*line == '|') { *line = 0; if (n < max) f[n++] = line + 1; else return max + 1; }
    return n;
}
/* número decimal com sinal opcional dentro de [lo, hi]; *ok = 0 se não for */
static i32 num(const char *s, i32 lo, i32 hi, int *ok) {
    i32 v = 0, neg = 0, k = 0;
    if (*s == '-') { neg = 1; s++; }
    for (; *s; s++, k++) { if (*s < '0' || *s > '9' || k > 8) { *ok = 0; return lo; } v = v * 10 + (*s - '0'); }
    if (!k) { *ok = 0; return lo; }
    if (neg) v = -v;
    if (v < lo || v > hi) { *ok = 0; return lo; }
    return v;
}
static u16 hm(const char *s, int *ok) {
    int k = 1, n = 0; i32 v;
    while (s[n] && n < 5) n++;
    if (!n) return NONE;
    v = num(s, 0, 2359, &k);
    if (!k || n != 4 || v % 100 > 59) { *ok = 0; return NONE; }
    return (u16)(v / 100 * 60 + v % 100);
}
/* lê o arquivo inteiro (até 4 KB) num bloco do tamanho exato; 0 se faltar, for maior que 4 KB ou faltar memória */
static char *load(const char *path, const char **err) {
    char *b = (char *)app_malloc(F3_FILE_MAX + 1), *c;
    if (!b) { *err = "Sem memoria"; return 0; }
    i32 n = file_read(path, b, F3_FILE_MAX + 1);
    if (n < 0) { app_free(b); *err = "Arquivo ausente"; return 0; }
    if (n > F3_FILE_MAX) { app_free(b); *err = "Arquivo grande demais"; return 0; }
    b[n] = 0;
    /* só os caracteres que as fontes da pulseira têm (ASCII 0x20..0x7a; '|' e '\n' são separadores e somem no parse): um byte estranho vira '?' */
    for (c = b; c < b + n; c++) if (*c != '\n' && *c != '|' && *c != '\r' && ((u8)*c < 0x20 || (u8)*c > 0x7a)) *c = '?';
    c = (char *)app_malloc((u32)n + 1);
    if (c) { mcopy(c, b, (u32)n + 1); app_free(b); b = c; }
    return b;
}
/* próxima linha (corta o '\n'); 0 no fim */
static char *next_line(char **p) {
    char *s = *p, *e;
    if (!s || !*s) return 0;
    for (e = s; *e && *e != '\n'; e++) ;
    if (*e) { *e = 0; *p = e + 1; } else *p = e;
    if (e > s && e[-1] == '\r') e[-1] = 0;
    return s;
}

static void load_index(V *s) {
    char *p, *l, *f[8]; int n, ok = 1;
    s->ibuf = load("/user/vg00.dat", &s->ierr);
    if (!s->ibuf) return;
    p = s->ibuf; l = next_line(&p);
    if (!l || l[0] != 'V' || l[1] != 'G' || l[2] != '1' || l[3]) { s->ierr = "Indice com erro"; return; }
    while ((l = next_line(&p)) != 0) {
        if (!*l) continue;
        n = split(l, f, 8);
        if (f[0][0] == 'H' && !f[0][1] && n == 2) s->hora = s->cfg_hora = num(f[1], 0, 1, &ok) == 1;
        else if (f[0][0] == 'Z' && !f[0][1] && n == 4 && s->nz < MAX_Z) { Zone *z = &s->z[s->nz++]; z->code = f[1]; z->off = num(f[2], -720, 840, &ok); z->name = f[3]; }
        else if (f[0][0] == 'D' && !f[0][1] && n == 6 && s->ndays < MAX_DAYS) {
            Day *d = &s->d[s->ndays++]; int i;
            d->n = (u8)num(f[1], 1, 99, &ok); d->date = (u32)num(f[2], 20000101, 20991231, &ok); d->city = f[4]; d->title = f[5]; d->zone = 0xff;
            for (i = 0; i < s->nz; i++) { const char *a = s->z[i].code, *b = f[3]; while (*a && *a == *b) { a++; b++; } if (!*a && !*b) d->zone = (u8)i; }
        }
        else ok = 0;
        if (!ok) break;
    }
    if (!ok || !s->ndays) { s->ierr = ok ? "Indice sem dias" : "Indice com erro"; s->ndays = 0; s->nz = 0; s->hora = s->cfg_hora = 0; }
}

static void load_day(V *s, int k) {
    char path[20], *p, *l, *f[10], *q; int n, ok = 1;
    if (s->dbuf) app_free(s->dbuf);
    s->dbuf = 0; s->nit = 0; s->npt = 0; s->day_ok = 0; s->scale_px = 0; s->scale_lab = ""; s->derr = 0;
    q = put(path, "/user/vg"); q = putn(q, s->d[k].n, 2); put(q, ".dat");
    s->dbuf = load(path, &s->derr);
    if (!s->dbuf) return;
    p = s->dbuf; l = next_line(&p);
    if (!l) { s->derr = "Arquivo vazio"; return; }
    n = split(l, f, 10);
    if (n != 5 || f[0][0] != 'V' || f[0][1] != 'G' || f[0][2] != '1' || f[0][3] || num(f[1], 1, 99, &ok) != s->d[k].n || (u32)num(f[2], 20000101, 20991231, &ok) != s->d[k].date || !ok) {
        s->derr = ok ? "Arquivo de outro dia" : "Arquivo com erro"; return;
    }
    while ((l = next_line(&p)) != 0) {
        if (!*l) continue;
        n = split(l, f, 10);
        if (f[0][0] == 'E' && !f[0][1] && n == 3) { s->scale_px = num(f[1], 1, MAP_S, &ok); s->scale_lab = f[2]; }
        else if (f[0][0] == 'P' && !f[0][1] && n == 4) {
            if (s->npt >= MAX_PTS) { ok = 0; break; }
            Pt *t = &s->pt[s->npt++]; t->x = (i16)num(f[1], 0, MAP_S - 1, &ok); t->y = (i16)num(f[2], 0, MAP_S - 1, &ok); t->n = (u16)num(f[3], 1, 999, &ok);
        }
        else if (f[0][0] == 'I' && !f[0][1] && n == 9) {
            if (s->nit >= MAX_ITEMS) { ok = 0; break; }
            Item *t = &s->it[s->nit++];
            t->t0 = hm(f[1], &ok); t->t1 = hm(f[2], &ok); t->kind = f[3][0]; t->title = f[4]; t->place = f[5];
            t->p = (i8)num(f[6], -1, s->npt - 1, &ok); t->approx = (u8)num(f[7], 0, 1, &ok); t->note = f[8];
        }
        else ok = 0;
        if (!ok) break;
    }
    if (!ok) { s->derr = "Arquivo com erro"; s->nit = 0; s->npt = 0; return; }
    s->day_ok = 1;
}

/* ---------- hora ---------- */
static void read_clock(V *s) {
    i32 r[16]; int i;
    if (!s->hora) return;
    for (i = 0; i < 16; i++) r[i] = 0;
    rtc_get_time(r);
    if (r[6] < 2024 || r[6] > 2099 || r[5] < 1 || r[5] > 12 || r[4] < 1 || r[4] > 31 || r[3] < 0 || r[3] > 23 || r[2] < 0 || r[2] > 59) { s->have_time = 0; s->hora = 0; return; }
    s->have_time = 1; s->now_min = r[3] * 60 + r[2]; s->today_date = (u32)(r[6] * 10000 + r[5] * 100 + r[4]);
    s->today = -1;
    for (i = 0; i < s->ndays; i++) if (s->d[i].date == s->today_date) s->today = (i8)i;
}
/* o fuso da pulseira ao abrir: o do dia de hoje; antes ou depois da viagem, o primeiro do índice (o de casa) */
static void default_zone(V *s) {
    s->wz = 0;
    if (s->have_time && s->today >= 0 && s->d[s->today].zone < s->nz) s->wz = s->d[s->today].zone;
}
/* minutos agora no fuso `zi` (0..1439) e a diferença de dia em relação à pulseira */
static i32 time_in(V *s, int zi, i32 *dday) {
    i32 m = s->now_min - s->z[s->wz].off + s->z[zi].off;
    *dday = 0;
    while (m < 0) { m += 1440; (*dday)--; }
    while (m >= 1440) { m -= 1440; (*dday)++; }
    return m;
}
/* o item em andamento ou o próximo do dia aberto, se ele for hoje; -1 senão */
static void calc_next(V *s) {
    int i; i32 dd, now;
    s->next = -1;
    if (!s->have_time || s->cur != s->today || !s->day_ok || !s->nz) return;
    now = time_in(s, s->d[s->cur].zone < s->nz ? s->d[s->cur].zone : s->wz, &dd);
    for (i = 0; i < s->nit; i++) {
        const Item *t = &s->it[i]; u16 k = t->t0 != NONE ? t->t0 : t->t1;
        if (t->t0 != NONE && t->t1 != NONE && t->t0 <= now && now < t->t1) { s->next = (i8)i; return; }
        if (k != NONE && k >= now) { s->next = (i8)i; return; }
    }
}

/* ---------- páginas ---------- */
static void on_click(lv_event_t *e);

static lv_obj_t *row(V *s, int i, const char *name, const char *sub) {
    char a[48], b[48];
    clip(a, name, 15); clip(b, sub, 19);
    return mk_row(s->list, i, a, b, on_click, s);
}
static void scroll_to_row(V *s, int i, int n) {
    i32 y = 48 + i * ROW_STEP - 120, max = 48 + n * ROW_STEP + 24 - SCREEN_H;
    if (y > max) y = max;
    if (y > 0) lv_obj_scroll_to_y(s->list, y, 0);
}
static void msg(V *s, const char *a, const char *b) {
    mk_text(s->root, 16, 150, SCREEN_W - 32, FT_BTN, C_WHITE, ALIGN_CENTER, a);
    mk_text(s->root, 16, 200, SCREEN_W - 32, FT_SMALL, C_MUTED, ALIGN_CENTER, b);
}

static void page_days(V *s) {
    char a[96], *q; int i, r = 0, hi = -1;
    if (!s->ndays) { mk_title(s->root, "Viagem"); msg(s, s->ierr ? s->ierr : "Sem roteiro", "Copie /user/vg00.dat (docs/viagem.md)"); return; }
    s->list = mk_scroll_page(s->root); mk_title(s->list, "Viagem");
    if (s->cfg_hora) { s->rows[r] = row(s, r, "Fusos", s->hora ? "hora nos fusos" : "hora indisponivel"); r++; }
    for (i = 0; i < s->ndays && r <= MAX_ITEMS; i++, r++) {
        q = put_date(a, s->d[i].date); q = put(q, " "); clip(q, s->d[i].city, 40);   /* o arquivo pode ter qualquer tamanho de campo */
        s->rows[r] = row(s, r, a, s->d[i].title);
        if (s->have_time && i == s->today) { set_bg_color(s->rows[r], C_NEXT); hi = r; }
    }
    mk_list_end(s->list, r);
    if (hi >= 0) scroll_to_row(s, hi, r);
}

static void page_day(V *s) {
    char a[48], b[64], *q; int i;
    const Day *d = &s->d[s->cur];
    q = put_date(a, d->date); q = put(q, " "); clip(q, d->city, 14);
    if (!s->day_ok) {
        mk_title(s->root, a);
        q = put(b, "vg"); q = putn(q, d->n, 2); put(q, ".dat: confira a copia");
        msg(s, s->derr ? s->derr : "Erro", b); return;
    }
    s->list = mk_scroll_page(s->root); mk_title(s->list, a);
    q = putn(b, s->npt, 1); put(q, s->npt == 1 ? " ponto" : " pontos");
    s->rows[0] = row(s, 0, "Mapa do dia", s->npt ? b : "sem pontos");
    calc_next(s);
    for (i = 0; i < s->nit; i++) {
        const Item *t = &s->it[i];
        q = put_span(b, t);
        if (t->p >= 0) { q = put(q, "  #"); putn(q, s->pt[t->p].n, 1); }
        s->rows[i + 1] = row(s, i + 1, t->title, b);
        if (i == s->next) set_bg_color(s->rows[i + 1], C_NEXT);
    }
    mk_list_end(s->list, s->nit + 1);
    if (s->next >= 0) scroll_to_row(s, s->next + 1, s->nit + 1);
}

/* linhas estimadas de um texto com `per` caracteres por linha (o rótulo quebra sozinho; isto só posiciona o que vem embaixo) */
static i32 est_lines(const char *t, i32 per) {
    i32 c = 0; for (; *t; t++) if (((u8)*t & 0xc0) != 0x80) c++;
    return c ? (c + per - 1) / per : 1;
}

static void page_item(V *s) {
    char a[48], *q; const Item *t = &s->it[s->item]; i32 y;
    s->list = mk_scroll_page(s->root);
    q = put(a, "Item "); q = putn(q, (u32)s->item + 1, 1); q = put(q, " de "); putn(q, s->nit, 1);
    mk_title(s->list, a);
    q = put_span(a, t);
    mk_text(s->list, 12, 44, SCREEN_W - 24, FT_NAME, s->item == s->next ? C_SERVE : C_A, ALIGN_LEFT, a);
    mk_text(s->list, 12, 86, SCREEN_W - 24, FT_BTN, C_WHITE, ALIGN_LEFT, t->title);
    y = 86 + est_lines(t->title, 14) * 34 + 10;
    /* um rótulo por linha: nada de '\n' no texto (a fonte pode não ter esse glifo; no emulador, sem ele, o desenho cai) */
    if (*t->place) { mk_text(s->list, 12, y, SCREEN_W - 24, FT_SMALL, C_MUTED, ALIGN_LEFT, t->place); y += est_lines(t->place, 18) * 28 + 4; }
    q = s->tmp;
    if (t->p >= 0) { q = put(q, "Ponto "); q = putn(q, s->pt[t->p].n, 1); put(q, t->approx ? " no mapa (aprox.)" : " no mapa"); }
    else put(q, t->kind == 'L' ? "Trajeto" : "Sem ponto no mapa");
    mk_text(s->list, 12, y, SCREEN_W - 24, FT_SMALL, C_MUTED, ALIGN_LEFT, s->tmp);
    y += 28 + 14;
    if (*t->note) { mk_text(s->list, 12, y, SCREEN_W - 24, FT_SMALL, C_WHITE, ALIGN_LEFT, t->note); y += est_lines(t->note, 18) * 28 + 10; }
    mk_box(s->list, 0, y, 10, 40, 0, C_BLACK);                   /* folga no fim da rolagem */
}

static void page_map(V *s) {
    char a[48], *q; lv_obj_t *m, *c; int i, j, dots = 0, last = -1;
    const Day *d = &s->d[s->cur];
    q = put(a, "Mapa "); put_date(q, d->date);
    mk_title(s->root, a);
    m = mk_box(s->root, MAP_X, MAP_Y, MAP_S, MAP_S, 16, C_CARD);
    /* norte para cima: um disco preto com N, o primeiro círculo do mapa (no emulador, o primeiro círculo de 26 px do mapa sai preto; causa não achada) */
    c = mk_circle(m, MAP_S - 20, 20, PT_D, C_BLACK); mk_text(c, 0, 1, PT_D, FT_TINY, C_WHITE, ALIGN_CENTER, "N");
    if (!s->npt) { mk_text(m, 10, 90, MAP_S - 20, FT_SMALL, C_MUTED, ALIGN_CENTER, "Sem pontos com coordenada"); }
    else {
        /* o caminho, na ordem do roteiro: pontinhos a cada 12 px */
        for (i = 0; i < s->nit; i++) {
            int p = s->it[i].p;
            if (p < 0 || p == last) continue;
            if (last >= 0) {
                i32 x0 = s->pt[last].x, y0 = s->pt[last].y, dx = s->pt[p].x - x0, dy = s->pt[p].y - y0;
                i32 len = (i32)isqrt((u32)(dx * dx + dy * dy)), n = len / DOT_STEP;
                for (j = 1; j < n && dots < MAX_DOTS; j++, dots++) mk_circle(m, x0 + dx * j / n, y0 + dy * j / n, 4, C_LINE);
            }
            last = p;
        }
        for (i = 0; i < s->npt; i++) {
            int nx = s->next >= 0 && s->it[s->next].p == i;
            c = mk_circle(m, s->pt[i].x, s->pt[i].y, PT_D, nx ? C_SERVE : C_A);
            putn(a, s->pt[i].n, 1);
            mk_text(c, 0, 1, PT_D, FT_TINY, C_BLACK, ALIGN_CENTER, a);
        }
    }
    if (s->npt && s->scale_px > 0) {
        mk_box(s->root, MAP_X + 4, MAP_Y + MAP_S + 14, s->scale_px, 6, 3, C_WHITE);
        mk_text(s->root, MAP_X + 12 + s->scale_px, MAP_Y + MAP_S + 2, 120, FT_SMALL, C_MUTED, ALIGN_LEFT, s->scale_lab);
    }
    j = 0; for (i = 0; i < s->nit; i++) if (s->it[i].p < 0) j++;
    q = putn(a, s->npt, 1); q = put(q, s->npt == 1 ? " ponto, " : " pontos, "); q = putn(q, (u32)j, 1); put(q, " fora do mapa");
    mk_text(s->root, 12, MAP_Y + MAP_S + 40, SCREEN_W - 24, FT_SMALL, C_MUTED, ALIGN_CENTER, a);
}

static void refresh_zones(V *s) {
    char a[TXT_MAX + 8], *q; int i; i32 dd;
    for (i = 0; i < s->nz; i++) {
        if (s->have_time) {
            i32 m = time_in(s, i, &dd); q = put_hm(a, (u32)m);
            if (dd) put(q, dd > 0 ? " +1" : " -1");
        } else put(a, "--:--");
        set_txt(s->l_time[i], s->c_time[i], a);
        q = put(a, "UTC"); q = put(q, s->z[i].off < 0 ? "-" : "+"); q = putn(q, (u32)absi(s->z[i].off) / 60, 1);
        if (absi(s->z[i].off) % 60) { q = put(q, ":"); q = putn(q, (u32)absi(s->z[i].off) % 60, 2); }
        if (i == s->wz) put(q, "  pulseira");
        set_txt(s->l_sub[i], s->c_sub[i], a);
    }
    if (s->have_time) { q = put_date(a, s->today_date); q = put(q, "/"); putn(q, s->today_date / 10000, 4); }
    else put(a, "Hora indisponivel");
    set_txt(s->l_date, s->c_date, a);
    q = put(a, "Pulseira: "); clip(q, s->nz ? s->z[s->wz].name : "", 10);
    set_txt(s->l_where, s->c_where, a);
}

static void page_zones(V *s) {
    int i; lv_obj_t *r;
    mk_title(s->root, "Fusos");
    s->l_date = mk_text(s->root, 0, 40, SCREEN_W, FT_SMALL, C_MUTED, ALIGN_CENTER, "");
    for (i = 0; i < s->nz; i++) {
        r = mk_box(s->root, 1, 74 + i * ROW_STEP, 254, ROW_H, 26, C_CARD);
        mk_text(r, 20, 8, 130, FT_BTN, C_WHITE, ALIGN_LEFT, s->z[i].name);
        s->l_sub[i] = mk_text(r, 20, 40, 220, FT_SMALL, C_MUTED, ALIGN_LEFT, "");
        s->l_time[i] = mk_text(r, 120, 6, 116, FT_NAME, C_WHITE, ALIGN_RIGHT, "");
        s->c_time[i][0] = s->c_sub[i][0] = 0;
    }
    s->rows[0] = mk_pill(s->root, 18, 74 + MAX_Z * ROW_STEP - 60, 220, "", &s->l_where, on_click, s);
    s->c_date[0] = s->c_where[0] = 0;
    refresh_zones(s);
}

static void show(V *s, int p) {
    int i;
    lv_obj_clean(s->root);
    s->list = 0; for (i = 0; i <= MAX_ITEMS; i++) s->rows[i] = 0;
    s->page = (u8)p;
    if (p == P_DAYS) page_days(s);
    else if (p == P_DAY) page_day(s);
    else if (p == P_ITEM) page_item(s);
    else if (p == P_MAP) page_map(s);
    else page_zones(s);
}

static void open_day(V *s, int k) {
    if (k != s->cur) { s->cur = (i8)k; load_day(s, k); }
    s->want = P_DAY;
}

static void on_click(lv_event_t *e) {
    V *s = (V *)lv_event_get_user_data(e); lv_obj_t *t = lv_event_get_target(e); int i;
    if (lv_event_get_code(e) != EV_CLICKED || s->want != P_NONE) return;
    for (i = 0; i <= MAX_ITEMS; i++) if (s->rows[i] && s->rows[i] == t) break;
    if (i > MAX_ITEMS) return;
    if (s->page == P_DAYS) {
        if (s->cfg_hora) { if (i == 0) { s->want = P_ZONES; return; } i--; }
        if (i < s->ndays) open_day(s, i);
    } else if (s->page == P_DAY) {
        if (i == 0) s->want = P_MAP;
        else if (i - 1 < s->nit) { s->item = (i8)(i - 1); s->want = P_ITEM; }
    } else if (s->page == P_ZONES && s->nz) {
        s->wz = (u8)((s->wz + 1) % s->nz); refresh_zones(s);
    }
}

static void tick(lv_timer_t *tm) {
    V *s = (V *)timer_user_data(tm);
    if (s->want != P_NONE) { int w = s->want; s->want = P_NONE; show(s, w); return; }
    if (s->hora && lv_tick_get() - s->t_clock >= CLOCK_MS) {
        i8 old = s->next;
        s->t_clock = lv_tick_get(); read_clock(s);
        if (s->page == P_ZONES) refresh_zones(s);
        else if (s->page == P_DAY && s->day_ok) {
            calc_next(s);
            if (old != s->next) {
                if (old >= 0 && s->rows[old + 1]) set_bg_color(s->rows[old + 1], C_CARD);
                if (s->next >= 0 && s->rows[s->next + 1]) set_bg_color(s->rows[s->next + 1], C_NEXT);
            }
        }
    }
}

static void *v_create(lv_obj_t *root) {
    V *s = (V *)app_malloc(sizeof(V));
    if (!s) return 0;
    fill8(s, 0, sizeof(V));
    s->root = root; s->cur = -1; s->item = -1; s->today = -1; s->next = -1; s->want = P_NONE;
    load_index(s);
    read_clock(s); default_zone(s); s->t_clock = lv_tick_get();
    if (s->have_time && s->today >= 0) { s->cur = s->today; load_day(s, s->today); show(s, P_DAY); }
    else show(s, P_DAYS);
    s->timer = lv_timer_create(tick, TICK_MS, s);
    return s;
}
static int v_back(void *st) {
    V *s = (V *)st; int p = s->want != P_NONE ? s->want : s->page;
    if (p == P_DAYS) return 0;
    s->want = (u8)(p == P_ITEM || p == P_MAP ? P_DAY : P_DAYS);
    return 1;
}
static void v_destroy(void *st) {
    V *s = (V *)st;
    if (s->timer) lv_timer_del(s->timer);
    s->timer = 0;
    if (s->dbuf) app_free(s->dbuf);
    if (s->ibuf) app_free(s->ibuf);
    app_free(s);
}
APP_EXPORT(viagem, "Viagem", 0, v_create, v_back, v_destroy)
