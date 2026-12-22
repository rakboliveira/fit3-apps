# SPDX-License-Identifier: Apache-2.0
"""the same file in the hub's default mode (the app is a window of its own, id 0x10)"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")); import toolkit as T
HERE = T.use("src", "emu")
import os, re, struct, sys
from rig import Rig, ROOT, A, BACK
src = open(os.path.join(HERE, "test_host.py")).read(); ns = {"__file__": os.path.join(HERE, "test_host.py"), "__name__": "x"}; exec(compile(src.split("def build")[0], "t", "exec"), ns)
r = ns["Rig"](); e = r.e; e.max_insns = 400_000_000; r.files["/user/hub/a00.f3x"] = open(sys.argv[1] if len(sys.argv) > 1 else T.f3x_path("explorador"), "rb").read()
m = []; cb = {}; e.w32(0x20109f08, 0x80005fcb)
e.hook(0x2c0f036c, lambda em: m.append(("on", em.arg(0))) or cb.update({em.arg(0): em.arg(1)}) or 0); e.hook(0x2c0f03f0, lambda em: m.append(("off", em.arg(0))) or 0); e.hook(0x2c224f2c, lambda em: 0)
r.create(); r.click(r.rows[2]); hs = r.manager_open(0x100); lst, page = r.children(hs)[:2]; assert "Explorador" in r.alltext(hs)
def feed(i, *w): e.write(0x205e0000, bytes([i]) + bytes(7) + struct.pack("<%di" % len(w), *w).ljust(48, b"\0")); e.call(cb[i], 0x205e0000)
row = r.children(lst)[1:13]; r.click(row[0]); feed(6, 77); r.tick += 300; r.timer_cb(); assert "77 bpm" in r.alltext(page), r.alltext(page)
r.calls.clear(); r.gesture(2); assert m == [("on", 6), ("off", 6)] and not any(c[0] == "wm_open" for c in r.calls) and not r.hidden(lst); print("PASS back in a sensor page returns to the list, the window stays")
r.gesture(2); assert ("wm_open", 3, 0xffffffff, 0, BACK) in r.calls; print("PASS back in the list leaves the app")
m.clear(); r.click(row[1]); feed(9, *range(12)); st = e.u32(r.win + 16); r.freed.clear(); e.call(A["obj_del"], hs); assert m == [("on", 9), ("off", 9)] and st in r.freed; print("PASS the window deleted with a sensor open (side key): closed once, freed")
