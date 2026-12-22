/* SPDX-License-Identifier: Apache-2.0 */
/* f3_ui.h: componentes de tela comuns aos apps, acima dos do ui.h do toolkit (mk_box, mk_text, mk_pill, set_txt).
 * O emulador não desenha caixas quadradas sem arredondamento: todo ponto ou marca usa raio >= 2. */
#ifndef F3_UI_H_APPS
#define F3_UI_H_APPS
#include "ui.h"

#define ROW_H 74                                                 /* linha de lista no tamanho das do relógio */
#define ROW_STEP 82

/* título pequeno e cinza no alto da página */
H lv_obj_t *mk_title(lv_obj_t *parent, const char *text) { return mk_text(parent, 0, 12, SCREEN_W, FT_SMALL, C_MUTED, ALIGN_CENTER, text); }

/* página preta de tela inteira, sem rolagem */
H lv_obj_t *mk_page(lv_obj_t *parent) { return mk_box(parent, 0, 0, SCREEN_W, SCREEN_H, 0, C_BLACK); }

/* página preta de tela inteira que rola na vertical (para listas) */
H lv_obj_t *mk_scroll_page(lv_obj_t *parent) {
    lv_obj_t *o = lv_obj_create(parent);
    lv_obj_set_size(o, SCREEN_W, SCREEN_H); lv_obj_set_pos(o, 0, 0); set_bg_color(o, C_BLACK); set_bg_opa(o, 255);
    set_border_width(o, 0); set_radius(o, 0); set_pad_all(o, 0); lv_obj_set_scrollbar_mode(o, 0);
    return o;
}

/* linha de lista (cartão com nome e subtítulo), a i-ésima abaixo do título; o clique vai para `cb` com `ud` */
H lv_obj_t *mk_row(lv_obj_t *list, int i, const char *name, const char *sub, void (*cb)(lv_event_t *), void *ud) {
    lv_obj_t *r = mk_box(list, 1, 48 + i * ROW_STEP, 254, ROW_H, 26, C_CARD);
    mk_text(r, 20, 8, 224, FT_BTN, C_WHITE, ALIGN_LEFT, name);
    mk_text(r, 20, 40, 224, FT_SMALL, C_MUTED, ALIGN_LEFT, sub);
    lv_obj_add_event_cb(r, cb, 0, ud);
    return r;
}
/* espaço depois da última de `n` linhas, para a última não ficar colada na borda ao rolar */
H void mk_list_end(lv_obj_t *list, int n) { mk_box(list, 0, 48 + n * ROW_STEP, 10, 24, 0, C_BLACK); }

/* círculo de diâmetro d com centro em (cx, cy) */
H lv_obj_t *mk_circle(lv_obj_t *parent, i32 cx, i32 cy, i32 d, u16 color) { return mk_box(parent, cx - d / 2, cy - d / 2, d, d, d / 2 + 1, color); }
/* move um círculo de diâmetro d para o centro (cx, cy) */
H void circle_move(lv_obj_t *o, i32 cx, i32 cy, i32 d) { lv_obj_set_pos(o, cx - d / 2, cy - d / 2); }
#endif
