/* SPDX-License-Identifier: Apache-2.0 */
/* app de teste (não vai para o relógio): tenta o que lib/ tem de recusar. Ao abrir: sensor_on(14) e file_save de 4097 bytes; depois um file_save de 4096.
 * O resultado de cada chamada vai para o texto de um label: "<on14> <save4097> <save4096>". */
#include "ui.h"
#include "f3_sensor.h"
#include "f3_file.h"
typedef struct { SensorLink link; u8 buf[4097]; } S;
static void cb(const u8 *r) { (void)r; }
static void *cr(lv_obj_t *root) {
    S *s = (S *)app_malloc(sizeof(S)); char t[16], *p;
    if (!s) return 0;
    fill8(s, 0, sizeof(S));
    int a = sensor_on(&s->link, SENSOR_WRIST_RAISE, cb, s), b = file_save("/user/limite.bin", s->buf, 4097), c = file_save("/user/limite.bin", s->buf, 4096);
    p = putn(t, (u32)a, 1); p = put(p, " "); p = putn(p, (u32)b, 1); p = put(p, " "); putn(p, (u32)c, 1);
    mk_text(root, 0, 100, SCREEN_W, FT_SMALL, C_WHITE, ALIGN_CENTER, t);
    return s;
}
static int bk(void *st) { (void)st; return 0; }
static void de(void *st) { S *s = (S *)st; sensor_off(&s->link); app_free(s); }
APP_EXPORT(limites, "Limites", 0, cr, bk, de)
