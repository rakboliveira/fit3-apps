# SPDX-License-Identifier: Apache-2.0
"""o contador no modo padrão do hub (o app é uma janela própria, id 0x10): conta, voltar sai do app pelo gerenciador de janelas, e os sensores 0 e 6 são desligados uma vez
    python -I tests/test_contador_host.py [build/contador.f3x]"""
import math, os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")); import toolkit as T
HERE = T.use("src", "emu")
from rig import A, BACK
src = open(os.path.join(HERE, "test_host.py")).read(); ns = {"__file__": os.path.join(HERE, "test_host.py"), "__name__": "x"}; exec(compile(src.split("def build")[0], "t", "exec"), ns)
r = ns["Rig"](); e = r.e; e.max_insns = 400_000_000; r.files["/user/hub/a00.f3x"] = open(sys.argv[1] if len(sys.argv) > 1 else T.f3x_path("contador"), "rb").read()
m = []; cb = {}; e.w32(0x20109f08, 0x80005fcb)
e.hook(0x2c0f036c, lambda em: m.append(("on", em.arg(0))) or cb.update({em.arg(0): em.arg(1)}) or 0); e.hook(0x2c0f03f0, lambda em: m.append(("off", em.arg(0))) or 0); e.hook(0x2c224f2c, lambda em: 0)
r.create(); r.click(r.rows[2]); hs = r.manager_open(0x100); assert "Fim da serie" in r.alltext(hs), r.alltext(hs)
def feed(i, data): e.write(0x205e0000, bytes([i]) + bytes(7) + data.ljust(48, b"\0")); e.call(cb[i], 0x205e0000)
G = 9.80665
for k in range(int(2 + 3 * 2.5 + 2) * 20):                      # 3 roscas de 2,5 s, uma leitura por tick
    u = k / 20 - 2; th = 1.05 * (1 - math.cos(2 * math.pi * u / 2.5)) if 0 <= u <= 7.5 else 0
    feed(0, struct.pack("<3f", G * math.sin(th), 0, G * math.cos(th)))
    if k % 20 == 0: feed(6, struct.pack("<i", 95))
    r.tick += 50; r.timer_cb()
t = r.alltext(hs); assert "3" in t and "95 bpm" in t and m == [("on", 0), ("on", 6)], (t, m); print("PASS abre como janela própria, conta 3 e mostra o BPM")
r.calls.clear(); r.gesture(2); assert ("wm_open", 3, 0xffffffff, 0, BACK) in r.calls and m == [("on", 0), ("on", 6)], (r.calls, m); print("PASS voltar sai do app pelo gerenciador de janelas")
st = e.u32(r.win + 16); r.freed.clear(); e.call(A["obj_del"], hs)
assert sorted(m) == sorted([("on", 0), ("on", 6), ("off", 0), ("off", 6)]) and len(m) == 4 and st in r.freed, m; print("PASS a janela apagada desliga os dois sensores uma vez e libera o estado")
assert r.files.get("/user/contador.txt", b"").startswith(b"CNT1\nT1 S1 R3 M95 X95 "), r.files.get("/user/contador.txt"); print("PASS a série aberta é gravada ao fechar")
