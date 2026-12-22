/* SPDX-License-Identifier: Apache-2.0 */
/* f3_sensor.h: ligar e desligar sensores do hub com segurança (docs/sensores.md).
 *
 * Regras que este código garante, porque quebrá-las afeta as funções do próprio relógio:
 *   - um unlisten para cada listen que retornou 0, nunca mais: o hub conta os usuários de cada sensor e aceita um unlisten que não corresponde a nada, baixando a contagem
 *     (o contador de passos ou o monitor de batimentos perderia o sensor até reiniciar);
 *   - o sensor 14 (levantar o pulso) é recusado: o firmware original escuta por ele, e sair do app desligaria o "levantar para acender";
 *   - não há função de taxa nem de modo aqui: são compartilhadas com o relógio.
 *
 * O callback roda na tarefa de sensores: só copia palavras (nada de LVGL, arquivo ou alocação). Ele recebe só o registro (byte 0 = id, dados a partir do byte 8), sem ponteiro do app.
 * Como um .f3x não tem globais graváveis, o app guarda o endereço do seu estado numa "caixa postal": uma palavra const volatile da própria imagem, que fica na RAM depois de
 * instalada. Por isso o app que usa sensores só funciona como .f3x.
 * Uma caixa postal por app, logo UM estado por app; mas vários sensores podem escrever nele ao mesmo tempo, um SensorLink por sensor, e o callback separa pelo byte 0.
 * Com um sensor: sensor_on / sensor_off. Com dois ou mais: sensor_on em cada link, com o MESMO estado, e sensors_off com todos de uma vez (sensor_off sozinho zeraria a caixa
 * e cegaria os outros). Um listen que falha não mexe na caixa dos que já estão ligados. */
#ifndef F3_SENSOR_H
#define F3_SENSOR_H
#include "ui.h"
#ifndef F3X_BUILD
#error "f3_sensor.h: o app precisa ser compilado como .f3x (a caixa postal fica na imagem)"
#endif

typedef void (*sensor_cb_t)(const u8 *rec);
#define sensor_listen_raw(id, cb)   F(0x2c0f036c, u32, (u32, sensor_cb_t))(id, cb)   /* 0 = ok */
#define sensor_unlisten_raw(id, cb) F(0x2c0f03f0, u32, (u32, sensor_cb_t))(id, cb)
#define SENSOR_MASK                 (*(volatile u32 *)0x20109f08)                      /* bit n = o hub tem o sensor n; bit 31 = hub pronto */
#define keep_screen_on()            F(0x2c224f2c, void, (void))()                       /* chamar a cada tick para a tela não apagar */
#define LIGHT_LUX                   (*(volatile u16 *)0x200f9b14)                      /* última leitura de luz; a luz não passa pelo hub */

#define SENSOR_ACCEL 0
#define SENSOR_GYRO 1
#define SENSOR_BARO 3
#define SENSOR_HR 6
#define SENSOR_WRIST_RAISE 14                                                           /* proibido */

/* a caixa postal: uma por app (cada app é um só arquivo compilado). MAILBOX = endereço do estado ligado, ou 0. O callback lê; sensor_on/sensor_off escrevem. */
static const volatile u32 f3_mailbox[2] __attribute__((section(".rodata.mailbox"), unused)) = { 0x4d424f58u, 0 };
#define MAILBOX (*(volatile u32 *)&f3_mailbox[1])

typedef struct {
    sensor_cb_t cb;
    u8 id, on;                                                   /* on = 1 só depois de um listen que retornou 0 */
} SensorLink;

enum { SENSOR_OK = 0, SENSOR_REFUSED = 1, SENSOR_MISSING = 2, SENSOR_FAILED = 3, SENSOR_BUSY = 4 };   /* BUSY: a caixa já aponta para outro estado */

/* o hub tem o sensor e está pronto? */
H int sensor_available(u32 id) { u32 m = SENSOR_MASK; return id < 31 && (m & 0x80000000u) && ((m >> id) & 1u); }

/* liga o sensor `id`. `state` vai para a caixa postal ANTES do listen (o primeiro registro pode chegar já dentro dele). Já ligado: não faz nada.
 * Se a caixa já aponta para outro estado, recusa (SENSOR_BUSY). Se o listen falha, a caixa volta ao que era: os sensores já ligados continuam escrevendo. */
H int sensor_on(SensorLink *l, u32 id, sensor_cb_t cb, void *state) {
    u32 prev = MAILBOX;
    if (l->on) return SENSOR_OK;
    if (id == SENSOR_WRIST_RAISE || id >= 31) return SENSOR_REFUSED;
    if (!sensor_available(id)) return SENSOR_MISSING;
    if (prev && prev != (u32)state) return SENSOR_BUSY;
    l->id = (u8)id; l->cb = cb; MAILBOX = (u32)state;
    if (sensor_listen_raw(id, cb) != 0) { MAILBOX = prev; return SENSOR_FAILED; }
    l->on = 1; return SENSOR_OK;
}
/* desliga, só se este link ligou. Pode ser chamada quantas vezes quiser: o unlisten sai uma vez só. */
H void sensor_off(SensorLink *l) {
    MAILBOX = 0;                                                 /* primeiro: o callback para de escrever no estado */
    if (!l->on) return;
    l->on = 0; sensor_unlisten_raw(l->id, l->cb);
}
/* desliga `n` links de uma vez: zera a caixa primeiro e faz um unlisten para cada link que ligou. Pode ser chamada quantas vezes quiser. */
H void sensors_off(SensorLink *ls, u32 n) {
    u32 i;
    MAILBOX = 0;
    for (i = 0; i < n; i++) sensor_off(&ls[i]);
}
#endif
