/* SPDX-License-Identifier: Apache-2.0 */
/* f3_num.h: números sem ponto flutuante. Os apps são compilados com -mfloat-abi=soft e sem libgcc: nada de float, nem de divisão de 64 bits
 * (__aeabi_uldivmod não existe). Divisão de 32 bits é a do hardware. */
#ifndef F3_NUM_H
#define F3_NUM_H
#include "ui.h"

/* os bits de um float IEEE 754 -> milésimos, arredondado. |valor| >= 2^21 satura em ±2.000.000.000; |valor| < 2^-11 vira 0 */
H i32 milli(u32 bits) {
    u32 e = (bits >> 23) & 0xffu, m = (bits & 0x7fffffu) | 0x800000u, v;
    i32 x = (i32)e - 127;                                        /* valor = m * 2^(x - 23) */
    if (x < -11) v = 0;
    else if (x >= 21) v = 2000000000u;
    else if (x >= 13) v = ((m >> 10) * 1000u) << (x - 13);       /* (m >> 10) < 2^14, então o produto < 2^24 */
    else v = ((m >> 4) * 1000u + (1u << (18 - x))) >> (19 - x);  /* (m >> 4) < 2^20: o produto < 2^30 */
    return (bits >> 31) ? -(i32)v : (i32)v;
}
/* inteiro com sinal em texto */
H char *puti(char *b, i32 v) { if (v < 0) { *b++ = '-'; return putn(b, (u32)-v, 1); } return putn(b, (u32)v, 1); }
/* v milésimos com `dec` casas (1 ou 2) */
H char *putm(char *b, i32 v, int dec) {
    u32 a = (u32)(v < 0 ? -v : v), d = dec == 2 ? 10u : 100u;
    a = (a + d / 2) / d;
    if (v < 0 && a) *b++ = '-';
    b = putn(b, a / (1000u / d), 1); b = put(b, "."); return putn(b, a % (1000u / d), dec);
}
H i32 clampi(i32 v, i32 lo, i32 hi) { return v < lo ? lo : v > hi ? hi : v; }
H i32 absi(i32 v) { return v < 0 ? -v : v; }
/* raiz quadrada inteira (piso), sem divisão */
H u32 isqrt(u32 n) {
    u32 r = 0, b = 1u << 30;
    while (b > n) b >>= 2;
    while (b) { if (n >= r + b) { n -= r + b; r = (r >> 1) + b; } else r >>= 1; b >>= 2; }
    return r;
}
#endif
