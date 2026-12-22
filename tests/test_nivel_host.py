# SPDX-License-Identifier: Apache-2.0
"""o nível no modo padrão do hub (o app é uma janela própria, id 0x10): voltar sai do app pelo gerenciador de janelas, e o sensor 0 é desligado uma vez
    python -I tests/test_nivel_host.py [build/nivel.f3x]"""
import os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")); import toolkit as T
HERE = T.use("src", "emu")
from rig import A, BACK
src = open(os.path.join(HERE, "test_host.py")).read(); ns = {"__file__": os.path.join(HERE, "test_host.py"), "__name__": "x"}; exec(compile(src.split("def build")[0], "t", "exec"), ns)
r = ns["Rig"](); e = r.e; e.max_insns = 400_000_000; r.files["/user/hub/a00.f3x"] = open(sys.argv[1] if len(sys.argv) > 1 else T.f3x_path("nivel"), "rb").read()
m = []; cb = {}; e.w32(0x20109f08, 0x80005fcb)
e.hook(0x2c0f036c, lambda em: m.append(("on", em.arg(0))) or cb.update({em.arg(0): em.arg(1)}) or 0); e.hook(0x2c0f03f0, lambda em: m.append(("off", em.arg(0))) or 0); e.hook(0x2c224f2c, lambda em: 0)
r.create(); r.click(r.rows[2]); hs = r.manager_open(0x100); assert "Zerar" in r.alltext(hs), r.alltext(hs)
def feed(*v): e.write(0x205e0000, bytes([0]) + bytes(7) + struct.pack("<3f", *v).ljust(48, b"\0")); e.call(cb[0], 0x205e0000)
for _ in range(10): feed(0, 0, 9.80665); r.tick += 50; r.timer_cb()
assert "0 graus" in r.alltext(hs), r.alltext(hs); print("PASS abre como janela própria e mostra 0 graus")
r.calls.clear(); r.gesture(2); assert ("wm_open", 3, 0xffffffff, 0, BACK) in r.calls and m == [("on", 0)], (r.calls, m); print("PASS voltar sai do app pelo gerenciador de janelas")
st = e.u32(r.win + 16); r.freed.clear(); e.call(A["obj_del"], hs); assert m == [("on", 0), ("off", 0)] and st in r.freed, m; print("PASS a janela apagada desliga o sensor uma vez e libera o estado")
