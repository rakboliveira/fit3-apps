# SPDX-License-Identifier: Apache-2.0
"""lib/f3_sensor.h com dois sensores no mesmo estado: os dois escrevem, um listen que falha não cega o outro, um estado diferente é recusado, e sensors_off faz um
unlisten por listen que deu certo, mesmo chamado duas vezes. Compila tests/fixtures/dois_sensores.c (um app de teste) e roda no emulador."""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sensor_rig import SensorRig, T, fl
sys.path.insert(0, os.path.join(T.REPO, "tools")); import build
out = build.build_source(os.path.join(T.REPO, "tests", "fixtures", "dois_sensores.c"), os.path.join(T.BUILD, "tests", "dois_sensores.f3x"))
res = []; ok = lambda n, c, o="": (res.append(bool(c)), print("%s %s %s" % ("PASS" if c else "FAIL", n, "" if c else o)))
acc = lambda: fl(0, 0, 9.8).ljust(32, b"\0"); hr = lambda: struct.pack("<i", 80).ljust(24, b"\0")


def labels(r): t = r.alltext(r.root); return t[0], (t[1] if len(t) > 1 else "")


# os dois ligam; o terceiro, com outro estado, é recusado sem chegar ao hub
r = SensorRig(out); r.open(); a, _ = labels(r)
ok("liga 0 e 6 no mesmo estado; outro estado recebe SENSOR_BUSY (4)", a == "0 0 4" and r.msgs == [(0, 0), (0, 6)], (a, r.msgs))
for _ in range(3): r.feed(0, acc())
r.feed(6, hr()); r.run(100)
ok("os dois sensores escrevem no estado", labels(r)[1] == "3 1", labels(r))
r.gesture(2)
ok("sair: um unlisten de cada, mesmo com sensors_off chamado duas vezes", sorted(r.msgs) == sorted([(0, 0), (0, 6), (1, 0), (1, 6)]) and len(r.msgs) == 4, r.msgs)
ok("  os usuários do próprio relógio ficam como estavam", r.users == r.stock, r.users)

# sem o sensor 6 no hub: o 0 liga e funciona; na saída só ele é desligado
r = SensorRig(out, mask=0x80000001); r.open(); a, _ = labels(r); r.feed(0, acc()); r.run(100)
ok("sem o sensor 6: 0 liga (2 = ausente) e escreve", a.split()[:2] == ["0", "2"] and labels(r)[1] == "1 0" and r.msgs == [(0, 0)], (a, labels(r), r.msgs))
r.gesture(2); ok("  sair desliga só o 0", r.msgs == [(0, 0), (1, 0)] and r.users == r.stock, r.msgs)

# listen do 6 recusado depois do 0 ligado: a caixa postal continua apontando para o estado e o 0 segue escrevendo; nenhum unlisten do 6
r = SensorRig(out); ev = []; cbs = {}
r.e.hook(0x2c0f036c, lambda em: ev.append(("listen", em.arg(0))) or cbs.update({em.arg(0): em.arg(1)}) or (1 if em.arg(0) == 6 else 0))
r.e.hook(0x2c0f03f0, lambda em: ev.append(("unlisten", em.arg(0))) or 0)
r.open(); a, _ = labels(r)
for _ in range(2): r.e.write(0x205e0000, bytes([0]) + bytes(7) + acc().ljust(48, b"\0")); r.e.call(cbs[0], 0x205e0000)
r.run(100)
ok("listen do 6 recusado (3): o 0 continua escrevendo", a.split()[:2] == ["0", "3"] and labels(r)[1] == "2 0", (a, labels(r)))
r.gesture(2); ok("  sair: unlisten só do 0, uma vez", ev == [("listen", 0), ("listen", 6), ("unlisten", 0)], ev)

# listen do 0 recusado: a caixa volta a 0; o 6 liga sozinho depois
r = SensorRig(out); ev = []
r.e.hook(0x2c0f036c, lambda em: ev.append(("listen", em.arg(0))) or (1 if em.arg(0) == 0 else 0)); r.e.hook(0x2c0f03f0, lambda em: ev.append(("unlisten", em.arg(0))) or 0)
r.open(); a, _ = labels(r); r.gesture(2)
ok("listen do 0 recusado: o 6 ainda liga, e só ele é desligado", a.split()[:2] == ["3", "0"] and ev == [("listen", 0), ("listen", 6), ("unlisten", 6)], (a, ev))
print("%d/%d" % (sum(res), len(res))); sys.exit(0 if all(res) else 1)
