# SPDX-License-Identifier: Apache-2.0
"""Capturas do contador no emulador, com as fontes substitutas de tools/fontes.py (local/fonts): esperando, no meio de uma série, série salva, sem acelerômetro.
    python -I tests/shots_contador.py [saida.png]      (padrão: docs/contador-telas.png)"""
import math, os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")); import toolkit as T
T.use("src", "emu")
from screenshot import Screen, children, A
from PIL import Image

FONTS = os.path.join(T.REPO, "local", "fonts")
if not os.path.isdir(FONTS): sys.exit("Faltam as fontes: rode tools/fontes.py (docs/testes.md).")
F = open(T.f3x_path("contador"), "rb").read(); G = 9.80665; out = []; tmp = os.path.join(T.BUILD, "shot.png")


def tela(mask, reps, pausa=0, bpm=None):
    s = Screen(T.image("main-hubtest.bin"), FONTS); e = s.e; H = {}; cb = {}
    def fo(em):
        if e.cstr(em.arg(0)) == "/user/hub/a00.f3x" and e.cstr(em.arg(1)) == "r": H["p"] = 0; return 7
        return 7 if e.cstr(em.arg(1)) == "w" else 0xfffffffe
    def fr(em): d = F[H["p"]:H["p"] + em.arg(2)]; e.write(em.arg(1), d); H["p"] += len(d); return len(d)
    e.hook(0x2c0c575c, fo); e.hook(0x2c142dcc, fr); e.hook(0x2c142ee0, lambda em: em.arg(2)); e.hook(0x2c142c24, lambda em: 0); e.hook(0x2c1435e0, lambda em: 0)
    e.hook(0x2c0f036c, lambda em: cb.update({em.arg(0): em.arg(1)}) or 0); e.hook(0x2c0f03f0, lambda em: cb.pop(em.arg(0)) and 0); e.hook(0x2c224f2c, lambda em: 0); e.hook(0x2c1423f8, lambda em: 1)
    e.w32(0x20109f08, mask); e.max_insns = 2_000_000_000; s.seed_txt(); s.load_fonts(); scr = e.call(0x2c1ecc64, 0, 0); s.show(scr)
    e.call(A["event_send"], children(e, children(e, scr)[1])[1], 7, 0); s.settle(2)
    dt = 0.06; n = int((1 + reps * 2.5 + 1 + pausa) / dt)                       # settle(1) anda 60 ms
    for k in range(n if reps or pausa else 20):
        u = k * dt - 1; th = 1.05 * (1 - math.cos(2 * math.pi * u / 2.5)) if 0 <= u <= reps * 2.5 else 0
        if 0 in cb: e.write(0x205e0000, bytes(8) + struct.pack("<3f", G * math.sin(th), 0, G * math.cos(th)).ljust(40, b"\0")); e.call(cb[0], 0x205e0000)
        if bpm and 6 in cb and k % 16 == 0: e.write(0x205e0000, bytes([6]) + bytes(7) + struct.pack("<i", bpm(k)).ljust(40, b"\0")); e.call(cb[6], 0x205e0000)
        s.settle(1)
    e.call(0x2c2782a8, scr); s.tick += 30; e.call(0x2c28a46c, max_insns=4_000_000_000); out.append(s.png(tmp, 1).copy())


tela(0x80005fcb, 0)                                                             # esperando: "Comece a serie", "-- bpm"
tela(0x80005fcb, 7, bpm=lambda k: 96 + k // 40)                                 # no meio de uma série
tela(0x80005fcb, 5, pausa=21.5, bpm=lambda k: 110)                              # a pausa fechou a série 1
tela(0x80000040, 0)                                                             # hub sem acelerômetro
W = Image.new("RGB", (256 * 4 + 50, 402 + 20), (90, 90, 96))
for i, im in enumerate(out): W.paste(im, (10 + i * 266, 10))
dst = sys.argv[1] if len(sys.argv) > 1 else os.path.join(T.REPO, "docs", "contador-telas.png"); W.save(dst, optimize=True); os.remove(tmp); print(dst, os.path.getsize(dst), "bytes")
