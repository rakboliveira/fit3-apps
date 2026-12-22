/* SPDX-License-Identifier: Apache-2.0 */
/* apps/contador/contador.c: contador de repetições com BPM para a Galaxy Fit3 (SM-R390, firmware R390XXU0AZA3), instalado como .f3x.
 *
 * Sensores: acelerômetro (0, 3 floats X Y Z em m/s²) e batimentos (6, int BPM no começo), os dois no mesmo estado (lib/f3_sensor.h: sensor_on em cada um, sensors_off na saída).
 * Sem o sensor 6 o app conta do mesmo jeito e mostra "-- bpm".
 *
 * Como conta (docs/contador.md): a cada 50 ms junta as leituras novas numa média (assim não depende da taxa do sensor, que não podemos mudar); em cada eixo tira a gravidade
 * com duas médias móveis inteiras (rápida - lenta); o primeiro eixo que passa de TH_MIN fica preso para a série; uma repetição é o sinal ir além do limite para um lado e depois
 * além do limite para o outro (histerese), com pelo menos REP_MIN_MS entre duas. Pega o pulso que gira (rosca: a gravidade troca de eixo) e o que sobe e desce (agachamento).
 * tools/contador_sim.py é a mesma conta em Python, para calibrar os #define com gravações do Explorador.
 *
 * Fechar a série: o botão "Fim da serie", ou PAUSE_MS sem repetição. Fecha com três pulsos e grava /user/contador.txt (texto, uma linha por série; docs/contador.md),
 * só nessa hora ou ao sair com uma série aberta. Sem ponto flutuante, sem divisão de 64 bits, sem globais graváveis. */
#include "ui.h"
#include "f3_sensor.h"
#include "f3_num.h"
#include "f3_file.h"
#include "f3_ui.h"

/* detecção (milésimos de m/s² e ms); tools/contador_sim.py lê estes valores daqui */
#define TH_MIN 800                                               /* menor amplitude que conta: ~0,08 g (agachamento com halteres dá ~0,15 g); abaixo é tremor */
#define TH_PCT 40                                                /* depois da primeira, o limite sobe para 40% do pico da repetição anterior */
#define REP_MIN_MS 800                                           /* duas repetições a menos disso: a segunda não conta (passos, vibração do motor) */
#define REP_GAP_MS 8000                                          /* parado esse tempo: o eixo é solto e a próxima repetição recomeça a busca */
#define PAUSE_MS 20000                                           /* sem repetição esse tempo: a série fecha sozinha */
#define MIN_REPS 2                                               /* fechar pela pausa ou ao sair: menos que isso é descartado (ajeitar o peso não vira série) */
#define CLAMP_A 30000                                            /* ±3 g */
#define VIBE_REP 1                                               /* vibração curta a cada repetição (0 = desliga) */
/* resto */
#define RING 32                                                  /* leituras guardadas entre dois ticks (potência de 2) */
#define TICK_MS 50
#define BPM_LO 30
#define BPM_HI 230
#define BPM_FRESH_MS 10000                                       /* BPM mais velho que isso: "--" */
#define MSG_MS 5000
#define LOG_MAX 2048                                             /* o arquivo inteiro; passando disso, os treinos mais antigos saem */
#define LOG_PATH "/user/contador.txt"
#define LOG_HEAD "CNT1\n"
#define LOG_HEAD_N 5

typedef struct {                                                 /* escrito pela tarefa de sensores */
    volatile u32 n, w[RING][3];                                  /* leituras do acelerômetro: as últimas RING, n = quantas chegaram */
    volatile u32 bpm, nb;                                        /* última palavra do sensor 6, quantas chegaram */
    volatile u32 busy;
} Shared;

typedef struct {
    u8 init, phase, ax;                                          /* phase 0 = procurando, 1 = no lado do primeiro pico, 2 = no lado oposto */
    signed char pol;
    i32 fs[3], ss[3];                                            /* média rápida x4 e lenta x32 */
    i32 band[3];
    i32 peak, amp;
    u32 t_move, t_rep, t_act;
} Det;

typedef struct {
    Shared sh;
    SensorLink link[2];                                          /* 0 = acelerômetro, 1 = batimentos */
    Det det;
    u8 failed, no_hr, has;
    i32 x[3];
    u32 seen, seen_b, t_open;
    u32 treino, serie, reps, t_start, t_last;
    i32 bpm; u32 t_bpm, b_sum, b_n, b_max;
    u32 t_msg; const char *msg; char msg_b[TXT_MAX];
    lv_obj_t *l_serie, *l_reps, *l_unit, *l_bpm, *l_state, *b_end, *l_end;
    lv_timer_t *timer;
    char t_serie[TXT_MAX], t_reps[TXT_MAX], t_unit[TXT_MAX], t_bpm_s[TXT_MAX], t_state[TXT_MAX], t_end[TXT_MAX];
    u32 len;
    char log[LOG_MAX + 4];
} Cnt;

/* ---- na tarefa de sensores: só copia ---- */
static void cnt_cb(const u8 *rec) {
    Shared *h = (Shared *)MAILBOX;
    if (!h) return;
    h->busy = 1;
    if (rec[0] == SENSOR_ACCEL) {
        const u32 *w = (const u32 *)(rec + 8); u32 n = h->n, j = n & (RING - 1);
        h->w[j][0] = w[0]; h->w[j][1] = w[1]; h->w[j][2] = w[2]; h->n = n + 1;
    } else if (rec[0] == SENSOR_HR) { h->bpm = *(const u32 *)(rec + 8); h->nb = h->nb + 1; }
    h->busy = 0;
}

/* ---- detecção: uma amostra a cada tick. Devolve 1 quando conta uma repetição. ---- */
static void det_free(Det *d) { d->phase = 0; d->amp = 0; }
static int det_step(Det *d, const i32 *x, u32 now, u32 reps) {
    int a, best = -1, hit = 0; i32 bv = 0, s, th;
    for (a = 0; a < 3; a++) {
        if (!d->init) { d->fs[a] = x[a] * 4; d->ss[a] = x[a] * 32; }
        else { d->fs[a] += x[a] - (d->fs[a] >> 2); d->ss[a] += x[a] - (d->ss[a] >> 5); }
        d->band[a] = (d->fs[a] >> 2) - (d->ss[a] >> 5);
    }
    d->init = 1;
    if (d->phase && now - d->t_act > REP_GAP_MS) det_free(d);
    if (!d->phase) {
        for (a = 0; a < 3; a++) { s = absi(d->band[a]); if (s > TH_MIN && s > bv) { bv = s; best = a; } }
        if (best >= 0) { d->ax = (u8)best; d->pol = d->band[best] > 0 ? 1 : -1; d->phase = 1; d->peak = bv; d->t_move = d->t_act = now; }
        return 0;
    }
    s = d->pol > 0 ? d->band[d->ax] : -d->band[d->ax];
    th = d->amp * TH_PCT / 100; if (th < TH_MIN) th = TH_MIN;
    if (d->phase == 1) {
        if (s > d->peak) d->peak = s;
        if (s < -th) {
            d->phase = 2; d->t_act = now;
            if (!reps || now - d->t_rep >= REP_MIN_MS) { hit = 1; d->t_rep = now; d->amp = d->peak; }
        }
    } else if (s > th) { d->phase = 1; d->peak = s; d->t_act = now; }
    return hit;
}

/* ---- o arquivo: texto, "CNT1\n" e uma linha por série "T<treino> S<serie> R<reps> M<bpm médio> X<bpm máximo> D<segundos>\n" ---- */
static u32 line_t(const char *p) { u32 v = 0; if (*p++ != 'T') return 0; while (*p >= '0' && *p <= '9') v = v * 10 + (u32)(*p++ - '0'); return v; }
static u32 line_end(const Cnt *s, u32 i) { while (i < s->len && s->log[i] != '\n') i++; return i < s->len ? i + 1 : i; }
static void log_cut(Cnt *s, u32 a, u32 b) { mcopy(s->log + a, s->log + b, s->len - b); s->len -= b - a; s->log[s->len] = 0; }

static void log_load(Cnt *s) {
    i32 n = file_read(LOG_PATH, s->log, LOG_MAX); u32 i, t, mx = 0;
    if (n >= LOG_HEAD_N && s->log[0] == 'C' && s->log[1] == 'N' && s->log[2] == 'T' && s->log[3] == '1' && s->log[4] == '\n') {
        s->len = (u32)n;
        while (s->len > LOG_HEAD_N && s->log[s->len - 1] != '\n') s->len--;     /* linha cortada no fim: fora */
        for (i = LOG_HEAD_N; i < s->len; i = line_end(s, i)) { t = line_t(s->log + i); if (t > mx) mx = t; }
    } else s->len = (u32)(put(s->log, LOG_HEAD) - s->log);   /* sem arquivo ou outro formato: começa um novo (só é gravado ao fechar uma série) */
    s->log[s->len] = 0; s->treino = mx + 1;
}
/* acrescenta a linha; sem espaço, tira o treino mais antigo inteiro (ou, se só sobrou o atual, a série mais antiga) */
static void log_add(Cnt *s, const char *ln, u32 ll) {
    while (s->len + ll > LOG_MAX && s->len > LOG_HEAD_N) {
        u32 t0 = line_t(s->log + LOG_HEAD_N), e = line_end(s, LOG_HEAD_N);
        if (t0 != s->treino) while (e < s->len && line_t(s->log + e) == t0) e = line_end(s, e);
        log_cut(s, LOG_HEAD_N, e);
    }
    mcopy(s->log + s->len, ln, ll); s->len += ll; s->log[s->len] = 0;
}

static void say(Cnt *s, const char *m) { s->msg = m; s->t_msg = lv_tick_get(); }

/* fecha a série aberta. manual = o botão (grava com 1 repetição); senão (pausa, saída) só com MIN_REPS. vibra = três pulsos */
static void close_set(Cnt *s, int manual, int vibra) {
    char ln[64], *p; u32 d, m;
    if (!s->reps) return;
    if (s->reps >= MIN_REPS || manual) {
        d = s->t_last - s->t_start; m = s->b_n ? (s->b_sum + s->b_n / 2) / s->b_n : 0;
        p = put(ln, "T"); p = putn(p, s->treino, 1); p = put(p, " S"); p = putn(p, s->serie, 1); p = put(p, " R"); p = putn(p, s->reps, 1);
        p = put(p, " M"); p = putn(p, m, 1); p = put(p, " X"); p = putn(p, s->b_max, 1); p = put(p, " D"); p = putn(p, (d + 500) / 1000, 1); p = put(p, "\n");
        log_add(s, ln, (u32)(p - ln));
        if (file_save(LOG_PATH, s->log, s->len) == FILE_OK) { p = put(s->msg_b, "Serie "); p = putn(p, s->serie, 1); put(p, " salva"); say(s, s->msg_b); }
        else say(s, "Erro ao salvar");
        if (vibra) motor_once(4, 1);
        s->serie++;
    }
    s->reps = 0; s->b_sum = s->b_n = s->b_max = 0; det_free(&s->det);
}

static void bpm_take(Cnt *s, u32 v) { s->b_sum += v; s->b_n++; if (v > s->b_max) s->b_max = v; }

static void draw(Cnt *s, u32 now) {
    char b[TXT_MAX + 12], *p; const char *st = "";
    p = put(b, "Serie "); putn(p, s->serie, 1); set_txt(s->l_serie, s->t_serie, b);
    putn(b, s->reps, 1); set_txt(s->l_reps, s->t_reps, b);                     /* FT_HUGE: só algarismos */
    set_txt(s->l_unit, s->t_unit, s->reps == 1 ? "repeticao" : "repeticoes");
    if (s->bpm && now - s->t_bpm < BPM_FRESH_MS) { p = putn(b, (u32)s->bpm, 1); put(p, " bpm"); } else put(b, "-- bpm");
    set_txt(s->l_bpm, s->t_bpm_s, b);
    if (s->failed) st = "Sensor indisponivel";
    else if (s->msg && now - s->t_msg < MSG_MS) st = s->msg;
    else if (!s->has) st = now - s->t_open > 5000 ? "Sem leitura do sensor" : "Esperando leitura";
    else if (!s->reps) st = "Comece a serie";
    set_txt(s->l_state, s->t_state, st);
}

static void cnt_tick(lv_timer_t *t) {
    Cnt *s = (Cnt *)timer_user_data(t); Shared *h = &s->sh; u32 now = lv_tick_get(), n = h->n, k, i, j; i32 sum[3] = { 0, 0, 0 }; int a;
    keep_screen_on();
    if (n != s->seen) {                                          /* média das leituras novas (as últimas RING, se vieram mais) */
        k = n - s->seen; if (k > RING) k = RING;
        for (i = n - k; i != n; i++) { j = i & (RING - 1); for (a = 0; a < 3; a++) sum[a] += clampi(milli(h->w[j][a]), -CLAMP_A, CLAMP_A); }
        for (a = 0; a < 3; a++) s->x[a] = sum[a] / (i32)k;
        s->seen = n; s->has = 1;
    }
    if (h->nb != s->seen_b) {
        s->seen_b = h->nb; i32 v = (i32)h->bpm;
        if (v >= BPM_LO && v <= BPM_HI) { s->bpm = v; s->t_bpm = now; if (s->reps) bpm_take(s, (u32)v); }
    }
    if (s->has && !s->failed && det_step(&s->det, s->x, now, s->reps)) {
        if (!s->reps) { s->t_start = s->det.t_move; if (s->bpm && now - s->t_bpm < BPM_FRESH_MS) bpm_take(s, (u32)s->bpm); }
        s->reps++; s->t_last = now;
        if (VIBE_REP) motor_once(1, 1);
    }
    if (s->reps && now - s->t_last >= PAUSE_MS) close_set(s, 0, 1);
    draw(s, now);
}

static void cnt_click(lv_event_t *e) {
    Cnt *s = (Cnt *)lv_event_get_user_data(e);
    if (lv_event_get_code(e) != EV_CLICKED || s->failed) return;
    if (s->reps) close_set(s, 1, 1); else say(s, "Nenhuma repeticao");
    draw(s, lv_tick_get());
}

static void *cnt_create(lv_obj_t *root) {
    Cnt *s = (Cnt *)app_malloc(sizeof(Cnt));
    if (!s) return 0;
    fill8(s, 0, sizeof(Cnt)); MAILBOX = 0; s->t_open = lv_tick_get(); s->serie = 1;
    log_load(s);
    /* ordem de criação (os testes contam com ela): série, repetições, unidade, bpm, aviso, botão */
    s->l_serie = mk_text(root, 0, 18, SCREEN_W, FT_NAME, C_WHITE, ALIGN_CENTER, "");
    s->l_reps = mk_text(root, 0, 84, SCREEN_W, FT_HUGE, C_A, ALIGN_CENTER, "0");
    s->l_unit = mk_text(root, 0, 186, SCREEN_W, FT_SMALL, C_MUTED, ALIGN_CENTER, "");
    s->l_bpm = mk_text(root, 0, 228, SCREEN_W, FT_NAME, C_B, ALIGN_CENTER, "");
    s->l_state = mk_text(root, 0, 282, SCREEN_W, FT_SMALL, C_MUTED, ALIGN_CENTER, "");
    s->b_end = mk_pill(root, 38, 326, 180, "Fim da serie", &s->l_end, cnt_click, s);
    put(s->t_end, "Fim da serie"); put(s->t_reps, "0");
    if (sensor_on(&s->link[0], SENSOR_ACCEL, cnt_cb, &s->sh) != SENSOR_OK) { s->failed = 1; set_bg_color(s->b_end, C_BTN_OFF); }
    if (sensor_on(&s->link[1], SENSOR_HR, cnt_cb, &s->sh) != SENSOR_OK) s->no_hr = 1;
    draw(s, s->t_open);
    s->timer = lv_timer_create(cnt_tick, TICK_MS, s);
    return s;
}
static int cnt_back(void *st) { (void)st; return 0; }           /* uma página só: o gesto de voltar sai do app */
static void cnt_destroy(void *st) {
    Cnt *s = (Cnt *)st;
    if (s->timer) lv_timer_del(s->timer);
    s->timer = 0; sensors_off(s->link, 2);                       /* primeiro: nada mais escreve no estado */
    close_set(s, 0, 0);                                          /* série aberta com MIN_REPS ou mais: grava, sem vibrar */
    if (!s->sh.busy) app_free(s);                                /* fechado no meio de um callback: melhor perder o bloco que liberá-lo sob a tarefa de sensores */
}
APP_EXPORT(contador, "Contador", 0, cnt_create, cnt_back, cnt_destroy)
