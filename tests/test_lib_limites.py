# SPDX-License-Identifier: Apache-2.0
"""lib/ recusa o que as regras proíbem: sensor_on(14) não chega ao hub, sensor_off depois de uma recusa não manda unlisten, file_save de mais de 4 KB não abre arquivo.
Compila tests/fixtures/limites.c (um app de teste) e roda no emulador."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sensor_rig import SensorRig, T
sys.path.insert(0, os.path.join(T.REPO, "tools")); import build
out = build.build_source(os.path.join(T.REPO, "tests", "fixtures", "limites.c"), os.path.join(T.BUILD, "tests", "limites.f3x"))
res = []; ok = lambda n, c, o="": (res.append(bool(c)), print("%s %s %s" % ("PASS" if c else "FAIL", n, "" if c else o)))
r = SensorRig(out, mask=0x80007fff); r.open(); txt = r.alltext(r.root)
ok("sensor_on(14) recusado, sem mensagem ao hub", txt and txt[0].split()[0] == "1" and not r.msgs, (txt, r.msgs))
ok("file_save de 4097 bytes recusado sem abrir arquivo; 4096 grava", txt[0].split()[1:] == ["3", "1"] and [len(w) for w in r.writes] == [4096], (txt, [len(w) for w in r.writes]))
r.gesture(2); ok("sair depois da recusa: nenhum unlisten", not r.msgs and r.users == r.stock, r.msgs)
print("%d/%d" % (sum(res), len(res))); sys.exit(0 if all(res) else 1)
