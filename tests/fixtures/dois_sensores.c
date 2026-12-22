/* SPDX-License-Identifier: Apache-2.0 */
/* app de teste (não vai para o relógio): dois sensores no mesmo estado (lib/f3_sensor.h). Ao abrir: sensor_on(0) e sensor_on(6) com o estado do app, e sensor_on(1) com
 * outro estado, que tem de ser recusado (SENSOR_BUSY). O primeiro label mostra "<on0> <on6> <on1>"; o segundo, a cada 50 ms, "<registros 0> <registros 6>".
 * Ao fechar: sensors_off duas vezes (o unlisten de cada link sai uma vez só). */
#include "ui.h"
#include "f3_sensor.h"
typedef struct { volatile u32 n0, n6, busy; SensorLink link[3]; u32 other; lv_obj_t *l; lv_timer_t *t; char c[TXT_MAX]; } S;
static void cb(const u8 *r) {
    S *s = (S *)MAILBOX;
    if (!s) return;
    s->busy = 1;
    if (r[0] == SENSOR_ACCEL) s->n0 = s->n0 + 1; else if (r[0] == SENSOR_HR) s->n6 = s->n6 + 1;
    s->busy = 0;
}
static void tick(lv_timer_t *t) {
    S *s = (S *)timer_user_data(t); char b[TXT_MAX], *p;
    p = putn(b, s->n0, 1); p = put(p, " "); putn(p, s->n6, 1); set_txt(s->l, s->c, b);
}
static void *cr(lv_obj_t *root) {
    S *s = (S *)app_malloc(sizeof(S)); char t[16], *p;
    if (!s) return 0;
    fill8(s, 0, sizeof(S)); MAILBOX = 0;
    int a = sensor_on(&s->link[0], SENSOR_ACCEL, cb, s), b = sensor_on(&s->link[1], SENSOR_HR, cb, s), c = sensor_on(&s->link[2], SENSOR_GYRO, cb, &s->other);
    p = putn(t, (u32)a, 1); p = put(p, " "); p = putn(p, (u32)b, 1); p = put(p, " "); putn(p, (u32)c, 1);
    mk_text(root, 0, 100, SCREEN_W, FT_SMALL, C_WHITE, ALIGN_CENTER, t);
    s->l = mk_text(root, 0, 140, SCREEN_W, FT_SMALL, C_WHITE, ALIGN_CENTER, "");
    s->t = lv_timer_create(tick, 50, s);
    return s;
}
static int bk(void *st) { (void)st; return 0; }
static void de(void *st) { S *s = (S *)st; lv_timer_del(s->t); sensors_off(s->link, 3); sensors_off(s->link, 3); if (!s->busy) app_free(s); }
APP_EXPORT(dois, "Dois", 0, cr, bk, de)
