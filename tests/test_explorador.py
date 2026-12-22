# SPDX-License-Identifier: Apache-2.0
"""Explorador on the real firmware code: the real LVGL, the real listen / unlisten / dispatch functions, a simulated sensor hub that counts users like the real one."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")); import toolkit as T
HERE = T.use("src", "emu")
import os, struct, sys, math, random, importlib.util
from rig import Rig as _R, ROOT, A
IMG = T.image("main-hubtest.bin"); F3X = open(sys.argv[1] if len(sys.argv) > 1 else T.f3x_path("explorador"), "rb").read()
sp = importlib.util.spec_from_file_location("leitor", os.path.join(T.REPO, "tools", "explorador_leitor.py")); L = importlib.util.module_from_spec(sp); sp.loader.exec_module(L)
LEN = {0: 32, 1: 32, 3: 16, 6: 24, 7: 32, 8: 32, 9: 48, 10: 1, 11: 48, 12: 24}
class R(_R):
    def __init__(self, mask=0x80005fcb):
        super().__init__(IMG); e = self.e; e.max_insns = 400_000_000; self.msgs = []; self.users = {i: (1 if i in (0, 6, 10) else 0) for i in range(15)}; self.stock = dict(self.users); self.awake = 0
        e.w32(0x20109f08, mask); self.nodes = {}
        for i in range(15):
            a = 0x205f0000 + 16 * i; e.w32(a, 0); e.w32(a + 4, 0); e.w32(0x20109ec8 + 4 * i, a if mask >> i & 1 else 0)
        self.nn = 0x205f1000
        def mal(em): self.nn += 16; return self.nn - 16
        e.hook(0x2c2be5c8, mal); e.hook(0x2c2be428, lambda em: 0); e.hook(0x2c2974f8, lambda em: 0); e.hook(0x2c0f1568, self._send)
        e.hook(0x2c224f2c, lambda em: self._aw()); self.files["/user/hub/a00.f3x"] = F3X
    def _aw(self): self.awake += 1; return 0
    def _send(self, em):
        t, i = self.e.read(em.arg(0), 2); self.msgs.append((t, i)); self.users[i] += 1 if t == 0 else -1 if t == 1 else 0; assert t in (0, 1), "the app sent a rate or mode message"; assert self.users[i] >= self.stock[i], "stole a user of sensor %d" % i; return 0
    def open(self):
        scr = super().create(); rows = self.children(self.children(scr)[1]); self.click(rows[1]); self.root = self.children(scr)[2]
        self.list, self.page = self.children(self.root)[:2]; self.row = self.children(self.list)[1:13]; p = self.children(self.page)
        self.title, self.v, self.dots, self.rate, self.st, self.rec = p[0], p[1:4], p[4:68], p[68], p[69], p[70]; return scr
    def feed(self, i, data):
        a = 0x205e0000; self.e.write(a, bytes([i]) + bytes(7) + data.ljust(48, b"\xee")); self.e.call(0x2c0f0474, a)
    def run(self, ms):
        for _ in range(ms // 100): self.tick += 100; self.timer_cb()
    def vals(self): return [self.text(x) for x in self.v]
res = []; ok = lambda n, c, o="": (res.append(bool(c)), print("%s %s %s" % ("PASS" if c else "FAIL", n, "" if c else o)))
fl = lambda *v: struct.pack("<%df" % len(v), *v); it = lambda *v: struct.pack("<%di" % len(v), *v)
r = R(); scr = r.open(); e = r.e
names = [r.alltext(x)[0] for x in r.row]; ok("12 rows, no sensor opened by the list", len(names) == 12 and not r.msgs, names)
ids = [6, 9, 8, 7, 11, 0, 1, 3, None, 10, 12]
for k, i in enumerate(ids):
    if i is None: continue
    r.msgs.clear(); r.click(r.row[k]); ok("%s opens sensor %d only" % (names[k], i), r.msgs == [(0, i)] and r.hidden(r.list) and not r.hidden(r.page) and r.text(r.title) == names[k], r.msgs)
    r.run(300); ok("  waits for readings", r.text(r.st) == "Esperando leitura", r.text(r.st))
    r.feed(i, (fl(1.5, -2.25, 9.81) if i in (0, 1) else fl(1013.25, 31.5) if i == 3 else b"\x01" if i == 10 else it(72, 810, 805, 790, 1, 2, 4242)).ljust(LEN[i], b"\0")); r.run(300)
    want = {0: ["X  1.50", "Y  -2.25", "Z  9.81"], 1: ["X  1.50", "Y  -2.25", "Z  9.81"], 3: ["1013.25 hPa", "31.5 C", ""], 6: ["", "72 bpm", ""], 7: ["", "72 %", ""], 8: ["72  810", "805  790", "1  2"], 9: ["72", "4242", ""], 11: ["72", "4242", ""], 10: ["", "1", ""], 12: ["", "72", ""]}[i]
    ok("  shows its values", r.vals() == want, r.vals())
    r.gesture(2); ok("  back returns to the list and closes it once", r.msgs == [(0, i), (1, i)] and not r.hidden(r.list) and r.hidden(r.page), r.msgs)
ok("the band's own users of every sensor are untouched", r.users == r.stock, r.users)
# light
r.msgs.clear(); e.write(0x200f9b14, struct.pack("<H", 345)); r.click(r.row[8]); r.run(600); ok("light is read from memory, no sensor message", r.vals()[1] == "345 lux" and not r.msgs, r.vals()); r.gesture(2)
# about
r.click(r.row[11]); r.run(300); ok("about page: no sensor, no record button", not r.msgs and r.hidden(r.rec) and r.vals()[0] == "Versao 1", r.vals()); r.gesture(2)
# recording the raw optical signal at 25 Hz until it is full
r.click(r.row[1]); nw = len(r.writes); r.click(r.rec); sent = []; n = 0
while len(r.writes) == nw and n < 2000:
    r.tick += 40; w = [int(2e6 + 3e4 * math.sin(n / 5)), 2, 3, 4, 5, 6, -n, 8, 9, 10, 11, 12]; sent.append(w); r.feed(9, it(*w)); n += 1
    if n % 5 == 0: r.timer_cb()
d = r.files["/user/exp09.bin"]; g = L.ler(d); got = [[L.inteiro(x) for x in ws] for _, ws in g["serie"]]
ok("recording: one write of at most 4 KB", len(r.writes) == nw + 1 and len(d) <= 4096, len(d))
ok("the reader gets back exactly what was sent (%d samples, %.1f s)" % (len(got), len(got) / 25), got == [[w[0], w[6]] for w in sent[:len(got)]] and len(got) > 240, len(got))
ok("whole records intact, 40 ms apart", [[L.inteiro(x) for x in ws] for _, ws in g["completos"]] == sent[:12] and {b[0] - a[0] for a, b in zip(g["serie"], g["serie"][1:])} == {40})
r.run(300); ok("the page says where it was saved, and the rate", r.text(r.st) == "Salvo: exp09.bin" and abs(float(r.text(r.rate).split("/")[0]) - 25) < 2, (r.text(r.st), r.text(r.rate)))
os.makedirs(T.BUILD, exist_ok=True); open(os.path.join(T.BUILD, "exp09-emulador.bin"), "wb").write(d)   # gravação sintética do emulador
# stop by hand, and stop by leaving
r.click(r.rec); [r.feed(9, it(*range(12))) for _ in range(5)]; r.click(r.rec); ok("stopping by hand saves what there is", len(L.ler(r.files["/user/exp09.bin"])["serie"]) == 5); r.gesture(2)
r.click(r.row[7]); r.click(r.rec); [r.feed(3, fl(1000 + k, 30).ljust(16, b"\0")) for k in range(20)]; nw = len(r.writes); r.gesture(2); g = L.ler(r.files["/user/exp03.bin"]); ok("leaving the page saves the recording", len(r.writes) == nw + 1 and [L.real(w[0]) for _, w in g["serie"]] == [1000.0 + k for k in range(20)])
r.click(r.row[9]); r.click(r.rec); [r.feed(10, bytes([k & 1])) for k in range(6)]; r.gesture(2); ok("one-byte records", [w[0] for _, w in L.ler(r.files["/user/exp10.bin"])["serie"]] == [0, 1, 0, 1, 0, 1])
r.click(r.row[0]); r.click(r.rec); nw = len(r.writes); r.click(r.rec); ok("nothing received: no file is written", len(r.writes) == nw and r.text(r.st) == "Nada para gravar", r.text(r.st)); r.gesture(2)
for k, i in enumerate(ids):                                                    # fill every sensor's buffer
    if i is None: continue
    r.click(r.row[k]); r.click(r.rec)
    for _ in range(1200): r.feed(i, bytes(LEN[i]))
    r.gesture(2); dd = r.files["/user/exp%02d.bin" % i]; L.ler(dd); assert len(dd) <= 4096
ok("every sensor: an overfull recording stops inside 4 KB and reads back", True)
# a stray record of another sensor; closing the window with a sensor open and recording
r.click(r.row[0]); r.feed(3, fl(1, 2).ljust(16, b"\0")); r.run(300); ok("records of another sensor are ignored", r.vals() == ["", "", ""], r.vals())
r.feed(6, it(80).ljust(24, b"\0")); r.click(r.rec); r.feed(6, it(81).ljust(24, b"\0")); r.msgs.clear(); st = r.app = r.e.u32(r.win + 16); r.freed.clear(); e.call(A["obj_del"], scr)
ok("closing the window: sensor closed once, recording saved, state freed", r.msgs == [(1, 6)] and st in r.freed and L.ler(r.files["/user/exp06.bin"])["serie"][0][1][0] == 81, r.msgs)
ok("the band's users are still untouched at the end", r.users == r.stock, r.users); ok("the screen is kept on only through the firmware's own call", r.awake > 0)
# a sensor the hub does not report
r = R(mask=0x8000000b); r.open(); r.click(r.row[1]); r.run(300); ok("a sensor the hub does not have: message, nothing sent, not recordable", r.text(r.st) == "Sensor indisponivel" and not r.msgs); r.click(r.rec); r.gesture(2); ok("  and nothing is closed on the way out", not r.msgs)
# number formatting against Python
r = R(); r.open(); r.click(r.row[5]); bad = []; random.seed(1); tests = [0.0, -0.0, 0.004, 0.005, -0.004, 0.0149, 9.80665, -9.80665, 156.9, -2000.0, 1999.99, 8191.9, 8192.5, 16000.0, 1e-9, 100000.0] + [random.uniform(-40, 40) for _ in range(150)] + [random.uniform(-2100, 2100) for _ in range(60)]
for v in tests:
    r.feed(0, fl(v, 0, 0).ljust(32, b"\0")); r.run(200); t = r.vals()[0][3:]
    if abs(float(t) - v) > 0.0062 + abs(v) * 2e-4: bad.append((v, t))
ok("%d floats formatted right" % len(tests), not bad, bad[:5]); r.gesture(2)
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2
r.click(r.row[1]); pos = {}; dots = set(r.dots)                                  # the position asked of the real lv_obj_set_pos (the rig's screen is not laid out)
def see(uc, a, n, _):
    o = uc.reg_read(UC_ARM_REG_R0)
    if o in dots: y = uc.reg_read(UC_ARM_REG_R2); pos[o] = (uc.reg_read(UC_ARM_REG_R1), y - (1 << 32) if y >> 31 else y)
hk = [r.e.uc.hook_add(UC_HOOK_CODE, see, begin=b + 0x277a24, end=b + 0x277a24) for b in (0x2c000000, 0x0c000000)]
for seq in ((-2**31, 2**31 - 1, 0), tuple(random.randrange(-2**31, 2**31) for _ in range(200)), (5,) * 70, tuple(range(100))):
    for v in seq: r.feed(9, it(v, 0, 0, 0, 0, 0, 0).ljust(48, b"\0"))
    r.run(300); bad = [q for q in pos.values() if not (0 <= q[0] <= 252 and 184 <= q[1] <= 241)]
    ok("plot of %d values stays inside its band" % len(seq), pos and not bad, bad[:4])
print("%d/%d" % (sum(res), len(res))); sys.exit(0 if all(res) else 1)
