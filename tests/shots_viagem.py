# SPDX-License-Identifier: Apache-2.0
"""Capturas do app Viagem no emulador com o roteiro FICTÍCIO (tests/fixtures/viagem_exemplo.json) e as fontes substitutas de tools/fontes.py (local/fonts):
roteiro do dia com o item em andamento, detalhe, minimapa, lista de dias e fusos. A hora do RTC é simulada (01/03/2030 11:40).
    python -I tests/shots_viagem.py [saida.png]      (padrão: docs/viagem-telas.png)"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")); import toolkit as T
T.use("src", "emu")
from screenshot import Screen, children, A
from PIL import Image
import viagem_export as X

FONTS = os.path.join(T.REPO, "local", "fonts")
if not os.path.isdir(FONTS): sys.exit("Faltam as fontes: rode tools/fontes.py (docs/testes.md).")
FIX = os.path.join(T.REPO, "tests", "fixtures", "viagem_exemplo.json")
files, _, _ = X.export(FIX, os.path.join(T.BUILD, "viagem_shots"), True)
FILES = {"/user/" + k: v for k, v in files.items()}; FILES["/user/hub/a00.f3x"] = open(T.f3x_path("viagem"), "rb").read()
tmp = os.path.join(T.BUILD, "shot.png"); out = []

s = Screen(T.image("main-hubtest.bin"), FONTS); e = s.e; H = {}
def fo(em):
    p, m = e.cstr(em.arg(0)), e.cstr(em.arg(1))
    if m == "r" and p in FILES: H["d"], H["p"] = FILES[p], 0; return 7
    return 0xfffffffe
def fr(em): d = H["d"][H["p"]:H["p"] + em.arg(2)]; e.write(em.arg(1), d); H["p"] += len(d); return len(d)
def rtc(em): e.write(em.arg(0), b"".join(v.to_bytes(4, "little") for v in (0, 0, 40, 11, 1, 3, 2030, 1, 0))); return 0
e.hook(0x2c0c575c, fo); e.hook(0x2c142dcc, fr); e.hook(0x2c142ee0, lambda em: em.arg(2)); e.hook(0x2c142c24, lambda em: 0); e.hook(0x2c1435e0, lambda em: 0)
e.hook(0x2c0cb8f4, rtc); e.hook(0x2c224f2c, lambda em: 0); e.hook(0x2c1423f8, lambda em: 1)
e.max_insns = 2_000_000_000; s.seed_txt(); s.load_fonts(); scr = e.call(0x2c1ecc64, 0, 0); s.show(scr)
e.call(A["event_send"], children(e, children(e, scr)[1])[1], 7, 0); s.settle(4)


def walk(o):
    yield o
    for c in children(e, o): yield from walk(c)


def tap(text):
    for o in walk(scr):
        for c in children(e, o):
            if e.u32(c) == 0x2c388a94 and e.cstr(e.u32(c + 0x2c)) == text: e.call(A["event_send"], o, 7, 0); s.settle(4); return
    raise SystemExit("sem %r na tela" % text)


def back(): e.write(0x20000400, b"\0" * 4); e.hook(0x2c279240, lambda em: 0x20000400); e.hook(0x2c279336, lambda em: 2); e.call(A["event_send"], scr, 12, 0); s.settle(4)


def shot():
    e.call(0x2c2782a8, scr); s.tick += 30; e.call(0x2c28a46c, max_insns=4_000_000_000); out.append(s.png(tmp, 1).copy())


shot()                                     # roteiro de hoje, rolado até o item em andamento
tap("Farol Velho"); shot()                 # detalhe
back(); tap("Mapa do dia"); shot()         # minimapa
back(); back(); shot()                     # lista de dias, hoje destacado
tap("Fusos"); s.settle(20); shot()         # três fusos
W = Image.new("RGB", (256 * len(out) + 10 * (len(out) + 1), 402 + 20), (90, 90, 96))
for i, im in enumerate(out): W.paste(im, (10 + i * 266, 10))
dst = sys.argv[1] if len(sys.argv) > 1 else os.path.join(T.REPO, "docs", "viagem-telas.png"); W.save(dst, optimize=True); os.remove(tmp); print(dst, os.path.getsize(dst), "bytes")
