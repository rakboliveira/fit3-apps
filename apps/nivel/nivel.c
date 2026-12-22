/* SPDX-License-Identifier: Apache-2.0 */
/* apps/nivel/nivel.c: nível de bolha para a Galaxy Fit3 (SM-R390, firmware R390XXU0AZA3), instalado como .f3x.
 *
 * Usa só o acelerômetro (sensor 0: 3 floats X Y Z em m/s², já lido em relógio real por outros projetos). Ao abrir, liga o sensor uma vez; ao sair, desliga uma vez
 * (lib/f3_sensor.h). A bolha sobe para o lado mais alto, como num nível de verdade; o número embaixo é a inclinação total em graus. Dentro de 1 grau a bolha fica
 * verde e a pulseira vibra curto uma vez. "Zerar" guarda a posição atual como zero (12 bytes em /user/nivel.bin, só quando tocado) para compensar a caixa do relógio.
 *
 * Eixos: supõe X para a direita da tela e Y para cima, como no Android. Não foi conferido no relógio: se a bolha andar ao contrário, troque NIVEL_SX ou NIVEL_SY.
 * Sem ponto flutuante: milli() converte os floats; o ângulo sai de uma tabela de senos. */
#include "ui.h"
#include "f3_sensor.h"
#include "f3_num.h"
#include "f3_file.h"
#include "f3_ui.h"

#define NIVEL_SX 1                                               /* bolha_x = centro + SX * X */
#define NIVEL_SY (-1)                                            /* bolha_y = centro + SY * Y (a tela cresce para baixo) */
#define CX 128                                                   /* centro do círculo */
#define CY 168
#define RING_D 204
#define BUB_D 40
#define REACH (RING_D / 2 - 4 - BUB_D / 2)                       /* deslocamento máximo da bolha: 78 px */
#define FULL 4905                                                /* 0,5 g (30 graus) leva a bolha à borda, em milésimos de m/s² */
#define CLAMP_A 20000                                            /* ±2 g: além disso é choque, não inclinação */
#define ZERO_MAX 3000                                            /* só zera com menos de ~18 graus */
#define C_LEVEL 0x3666                                           /* verde */
#define NIVEL_PATH "/user/nivel.bin"
#define NIVEL_MAGIC 0x3156494eu                                  /* "NIV1" */

typedef struct { u32 magic; i32 zx, zy; } NivelFile;

typedef struct {                                                 /* escrito pela tarefa de sensores */
    volatile u32 n, w[3], busy;
} Shared;

typedef struct {
    Shared sh;
    SensorLink link;
    u8 failed, level, has;
    i32 fx, fy, fz;                                              /* filtrados, milésimos de m/s² */
    i32 zx, zy;                                                  /* zero guardado */
    i32 bx, by, deg;                                             /* o que está desenhado */
    u32 seen, t_open, t_msg;
    const char *msg;                                             /* aviso temporário (zerar) */
    lv_obj_t *bubble, *l_deg, *l_state, *b_zero, *l_zero;
    lv_timer_t *timer;
    char t_deg[TXT_MAX], t_state[TXT_MAX], t_zero[TXT_MAX];
} Nivel;

/* sen(0..90 graus) em milésimos */
static const u16 SIN1000[91] = {
    0, 17, 35, 52, 70, 87, 105, 122, 139, 156, 174, 191, 208, 225, 242, 259, 276, 292, 309, 326, 342, 358, 375, 391, 407, 423, 438, 454, 469, 485, 500,
    515, 530, 545, 559, 574, 588, 602, 616, 629, 643, 656, 669, 682, 695, 707, 719, 731, 743, 755, 766, 777, 788, 799, 809, 819, 829, 839, 848, 857, 866,
    875, 883, 891, 899, 906, 914, 921, 927, 934, 940, 946, 951, 956, 961, 966, 970, 974, 978, 982, 985, 988, 990, 993, 995, 996, 998, 999, 999, 1000, 1000 };

/* ---- na tarefa de sensores: só copia ---- */
static void nivel_cb(const u8 *rec) {
    Shared *h = (Shared *)MAILBOX;
    if (!h || rec[0] != SENSOR_ACCEL) return;
    h->busy = 1;
    const u32 *w = (const u32 *)(rec + 8);
    h->w[0] = w[0]; h->w[1] = w[1]; h->w[2] = w[2]; h->n = h->n + 1;
    h->busy = 0;
}

/* inclinação total em graus (0..180) a partir de x, y, z em milésimos */
static i32 tilt_deg(i32 x, i32 y, i32 z) {
    u32 h2 = (u32)(x * x) + (u32)(y * y), g = isqrt(h2 + (u32)(z * z)), h = isqrt(h2), r, d = 0;
    if (!g) return 0;
    r = h * 1000u / g;
    while (d < 90 && SIN1000[d] < r) d++;
    if (d && r - SIN1000[d - 1] < SIN1000[d] - r) d--;           /* o mais próximo */
    return z < 0 ? 180 - (i32)d : (i32)d;
}

static void show_state(Nivel *s, const char *t) { set_txt(s->l_state, s->t_state, t); }

static void draw(Nivel *s) {
    char b[TXT_MAX + 12], *p;
    if (s->failed) { show_state(s, "Sensor indisponivel"); return; }
    if (!s->has) { show_state(s, lv_tick_get() - s->t_open > 5000 ? "Sem leitura do sensor" : "Esperando leitura"); return; }
    i32 x = s->fx - s->zx, y = s->fy - s->zy;
    i32 dx = NIVEL_SX * x * REACH / FULL, dy = NIVEL_SY * y * REACH / FULL;
    u32 d = isqrt((u32)(dx * dx + dy * dy));
    if (d > REACH) { dx = dx * REACH / (i32)d; dy = dy * REACH / (i32)d; }
    if (dx != s->bx || dy != s->by) { s->bx = dx; s->by = dy; circle_move(s->bubble, CX + dx, CY + dy, BUB_D); }
    i32 deg = tilt_deg(x, y, s->fz);
    if (!s->level && deg <= 1) { s->level = 1; set_bg_color(s->bubble, C_LEVEL); motor_once(1, 1); }
    else if (s->level && deg >= 3) { s->level = 0; set_bg_color(s->bubble, C_A); }
    s->deg = deg;
    p = putn(b, (u32)deg, 1); put(p, deg == 1 ? " grau" : " graus"); set_txt(s->l_deg, s->t_deg, b);
    show_state(s, s->msg && lv_tick_get() - s->t_msg < 2500 ? s->msg : "");
}

static void nivel_tick(lv_timer_t *t) {
    Nivel *s = (Nivel *)timer_user_data(t); Shared *h = &s->sh;
    keep_screen_on();
    if (h->n != s->seen) {
        s->seen = h->n;
        i32 x = clampi(milli(h->w[0]), -CLAMP_A, CLAMP_A), y = clampi(milli(h->w[1]), -CLAMP_A, CLAMP_A), z = clampi(milli(h->w[2]), -CLAMP_A, CLAMP_A);
        if (!s->has) { s->fx = x; s->fy = y; s->fz = z; s->has = 1; }
        else { s->fx += (x - s->fx) / 4; s->fy += (y - s->fy) / 4; s->fz += (z - s->fz) / 4; }   /* suaviza o tremor da mão */
    }
    draw(s);
}

static void nivel_click(lv_event_t *e) {
    Nivel *s = (Nivel *)lv_event_get_user_data(e);
    if (lv_event_get_code(e) != EV_CLICKED || s->failed || !s->has) return;
    s->t_msg = lv_tick_get();
    if (absi(s->fx) > ZERO_MAX || absi(s->fy) > ZERO_MAX || s->fz <= 0) { s->msg = "Inclinado demais"; motor_once(4, 1); draw(s); return; }
    NivelFile f = { NIVEL_MAGIC, s->fx, s->fy };
    if (file_save(NIVEL_PATH, &f, sizeof f) == FILE_OK) { s->zx = s->fx; s->zy = s->fy; s->msg = "Zerado"; s->level = 1; set_bg_color(s->bubble, C_LEVEL); motor_once(1, 1); }
    else { s->msg = "Erro ao salvar"; motor_once(4, 1); }
    draw(s);
}

static void *nivel_create(lv_obj_t *root) {
    Nivel *s = (Nivel *)app_malloc(sizeof(Nivel));
    if (!s) return 0;
    fill8(s, 0, sizeof(Nivel)); MAILBOX = 0; s->t_open = lv_tick_get();
    NivelFile f;
    if (file_load(NIVEL_PATH, &f, sizeof f) && f.magic == NIVEL_MAGIC && absi(f.zx) <= ZERO_MAX && absi(f.zy) <= ZERO_MAX) { s->zx = f.zx; s->zy = f.zy; }
    /* ordem de criação (os testes contam com ela): título, anel, fundo do anel, alvo, miolo do alvo, bolha, graus, aviso, botão */
    mk_title(root, "Nivel");
    mk_circle(root, CX, CY, RING_D, C_LINE);
    mk_circle(root, CX, CY, RING_D - 4, C_BLACK);
    mk_circle(root, CX, CY, BUB_D + 8, C_LINE);
    mk_circle(root, CX, CY, BUB_D + 4, C_BLACK);
    s->bubble = mk_circle(root, CX, CY, BUB_D, C_A);
    s->l_deg = mk_text(root, 0, 280, SCREEN_W, FT_NAME, C_WHITE, ALIGN_CENTER, "");
    s->l_state = mk_text(root, 0, 318, SCREEN_W, FT_SMALL, C_MUTED, ALIGN_CENTER, "");
    s->b_zero = mk_pill(root, 58, 344, 140, "Zerar", &s->l_zero, nivel_click, s);
    put(s->t_zero, "Zerar");
    if (sensor_on(&s->link, SENSOR_ACCEL, nivel_cb, &s->sh) != SENSOR_OK) { s->failed = 1; lv_obj_add_flag(s->bubble, FL_HIDDEN); set_bg_color(s->b_zero, C_BTN_OFF); }
    draw(s);
    s->timer = lv_timer_create(nivel_tick, 50, s);
    return s;
}
static int nivel_back(void *st) { (void)st; return 0; }        /* uma página só: o gesto de voltar sai do app */
static void nivel_destroy(void *st) {
    Nivel *s = (Nivel *)st;
    if (s->timer) lv_timer_del(s->timer);
    s->timer = 0; sensor_off(&s->link);
    if (!s->sh.busy) app_free(s);                                /* fechado no meio de um callback: melhor perder o bloco que liberá-lo sob a tarefa de sensores */
}
APP_EXPORT(nivel, "Nivel", 0, nivel_create, nivel_back, nivel_destroy)
