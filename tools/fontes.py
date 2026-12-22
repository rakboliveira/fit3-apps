# SPDX-License-Identifier: Apache-2.0
"""Gera fontes substitutas para as capturas de tela do emulador: o Roboto oficial (Apache-2.0) convertido com lv_font_conv no formato e com os nomes que o firmware
carrega de /nand/system/font/. NÃO são as fontes do relógio (as da Samsung não vêm para cá): servem para ver o layout no PC. Saem em local/fonts/, que o git ignora.

    python -I tools/fontes.py <pasta com Roboto-Regular.ttf, Roboto-Medium.ttf e Roboto-Bold.ttf> [lv_font_conv]

lv_font_conv: o comando no PATH, ou o caminho do executável (ex.: ~/tools/lv_font_conv/node_modules/.bin/lv_font_conv.cmd)."""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import toolkit as T

OUT = os.path.join(T.REPO, "local", "fonts")
# os nomes que o fonts_init do R390XXU0AZA3 abre (docs/details.md do toolkit, seção 6); o LED digital vira Roboto
FONTS = [("ROBOTO_%d" % s, "Regular", s) for s in (20, 22, 24, 26, 28, 30, 32, 34, 36, 40, 48, 50, 86)] + \
        [("ROBOTO_MEDIUM_%d" % s, "Medium", s) for s in (20, 23, 24, 28, 30, 32, 36, 40, 44, 48, 86)] + [("ROBOTO_BOLD_60", "Bold", 60), ("LED_DIGITAL_32", "Regular", 32)]


def main(argv):
    if not argv: sys.exit(__doc__)
    src = argv[0]; conv = argv[1] if len(argv) > 1 else "lv_font_conv"
    os.makedirs(OUT, exist_ok=True)
    for name, style, size in FONTS:
        out = os.path.join(OUT, "FONT_%s_GBK_en.bin" % name)
        subprocess.run([conv, "--font", os.path.join(src, "Roboto-%s.ttf" % style), "-r", "0x20-0x7E,0xB0", "--size", str(size), "--format", "bin", "--bpp", "2",
                        "--no-compress", "-o", out], check=True, shell=conv.lower().endswith(".cmd"))
    print("%d fontes em %s" % (len(FONTS), OUT))


if __name__ == "__main__": main(sys.argv[1:])
