# SPDX-License-Identifier: Apache-2.0
"""Nível de bolha no código real do firmware (emulador do fit3-toolkit): só o sensor 0, um listen e um unlisten, a bolha anda para o lado certo e para na borda,
o ângulo, o zero guardado em arquivo pequeno, e as saídas (gesto de voltar, janela apagada, sensor ausente, listen recusado).
    python -I tests/test_nivel.py [build/nivel.f3x]"""
import math, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sensor_rig import SensorRig, T, A, fl

F3X = sys.argv[1] if len(sys.argv) > 1 else T.f3x_path("nivel")
CX, CY, D, REACH, G = 128, 168, 40, 78, 9.80665
C_A, C_LEVEL = 0x7e5f, 0x3666
res = []; ok = lambda n, c, o="": (res.append(bool(c)), print("%s %s %s" % ("PASS" if c else "FAIL", n, "" if c else o)))


def app(r):
    k = r.children(r.root); return dict(bubble=k[5], deg=k[6], state=k[7], zero=k[8])


def opened(**kw):
    r = SensorRig(F3X, **kw); r.open(); o = app(r); r.track(o["bubble"]); return r, o


def center(r, o):
    p = r.where.get(o["bubble"]); return (CX, CY) if p is None else (p[0] + D // 2, p[1] + D // 2)


def tilt(r, x, y, z, ms=1000):
    for _ in range(ms // 50): r.feed(0, fl(x, y, z).ljust(32, b"\0")); r.run(50)


# abrir: um listen do sensor 0 e nada mais
r, o = opened()
ok("abrir liga só o sensor 0, uma vez", r.msgs == [(0, 0)], r.msgs)
r.run(300); ok("sem leitura: espera", r.text(o["state"]) == "Esperando leitura" and r.text(o["deg"]) == "", (r.text(o["state"]), r.text(o["deg"])))
ok("a tela fica acesa pela chamada do próprio firmware", r.awake > 0)

# plano: bolha no centro, 0 graus, verde e uma vibração curta
r.calls.clear(); tilt(r, 0, 0, G)
ok("plano: bolha no centro", center(r, o) == (CX, CY), center(r, o))
ok("plano: 0 graus", r.text(o["deg"]) == "0 graus", r.text(o["deg"]))
ok("plano: bolha verde e uma vibração curta", r.colors.get(o["bubble"]) == C_LEVEL and r.calls.count(("motor", 1, 1)) == 1, (r.colors.get(o["bubble"]), r.calls))

# lado direito para baixo (X negativo): a bolha sobe para a esquerda; topo para baixo (Y negativo): a bolha vai para baixo
a = G * math.sin(math.radians(10)); c = G * math.cos(math.radians(10))
tilt(r, -a, 0, c); x, y = center(r, o)
ok("direita para baixo: bolha à esquerda, na mesma altura", x < CX - 10 and y == CY, (x, y))
ok("  10 graus", r.text(o["deg"]) == "10 graus", r.text(o["deg"]))
ok("  sai do verde", r.colors.get(o["bubble"]) == C_A, r.colors.get(o["bubble"]))
tilt(r, 0, -a, c); x, y = center(r, o)
ok("topo para baixo: bolha embaixo, no meio", y > CY + 10 and x == CX, (x, y))
tilt(r, a, a, c * 0.98); x, y = center(r, o)
ok("diagonal: bolha em cima e à direita", x > CX and y < CY, (x, y))

# proporção e limite: 30 graus chega na borda, mais que isso fica na borda
s30 = G * math.sin(math.radians(30)); tilt(r, -s30, 0, G * math.cos(math.radians(30))); x, y = center(r, o)
ok("30 graus: bolha na borda", abs((CX - x) - REACH) <= 2 and r.text(o["deg"]) == "30 graus", (x, y, r.text(o["deg"])))
worst = 0
for v in ((-G, 0, 0), (0, G, 0), (G, G, 0), (-15, 15, 1), (60, -60, 5), (1e6, -1e6, 0), (-3e38, 3e38, 0), (5, 5, -9)):
    tilt(r, *v, ms=600); x, y = center(r, o); worst = max(worst, math.hypot(x - CX, y - CY))
ok("inclinação extrema ou choque: a bolha nunca sai do anel", worst <= REACH + 1, worst)
tilt(r, 0, 0, -G); ok("de cabeça para baixo: 180 graus", r.text(o["deg"]) == "180 graus", r.text(o["deg"]))

# Zerar: com 3 graus, guarda 12 bytes uma vez e passa a mostrar 0
r.writes.clear(); r.calls.clear(); s3 = G * math.sin(math.radians(3))
tilt(r, s3, 0, G * math.cos(math.radians(3)), ms=2000); r.click(o["zero"]); r.run(100)
f = r.files.get("/user/nivel.bin", b"")
ok("Zerar grava um arquivo de 12 bytes, uma vez", len(r.writes) == 1 and len(f) == 12 and f[:4] == b"NIV1", (len(r.writes), f))
ok("  e a bolha volta ao centro com 0 graus", center(r, o) == (CX, CY) and r.text(o["deg"]) == "0 graus", (center(r, o), r.text(o["deg"])))
ok("  avisa 'Zerado'", r.text(o["state"]) == "Zerado", r.text(o["state"]))
r.run(3000); ok("  o aviso some", r.text(o["state"]) == "", r.text(o["state"]))
nw = len(r.writes); tilt(r, -s30, 0, G * math.cos(math.radians(30))); r.click(o["zero"]); r.run(100)
ok("Zerar inclinado demais: não grava e avisa", len(r.writes) == nw and r.text(o["state"]) == "Inclinado demais", (len(r.writes), r.text(o["state"])))
ok("nenhuma outra gravação enquanto o app roda", len(r.writes) == 1, len(r.writes))

# sair pelo gesto de voltar: um unlisten, o bloco liberado
st = r.e.u32(r.win + 16); r.freed.clear(); r.calls.clear(); r.gesture(2)
ok("voltar fecha o app e libera o estado", st in r.freed and not r.e.u32(r.win + 16), (r.freed, r.calls))
ok("  desliga o sensor 0 uma vez", r.msgs == [(0, 0), (1, 0)], r.msgs)
ok("  os usuários do próprio relógio ficam como estavam", r.users == r.stock, r.users)

# reabrir: o zero guardado é lido
r2, o2 = opened(files={"/user/nivel.bin": f}); tilt(r2, s3, 0, G * math.cos(math.radians(3)), ms=2000)
ok("reabrir lê o zero do arquivo", center(r2, o2) == (CX, CY) and r2.text(o2["deg"]) == "0 graus", (center(r2, o2), r2.text(o2["deg"])))
bad = struct.pack("<Iii", 0x3156494e, 90000, 0); r3, o3 = opened(files={"/user/nivel.bin": bad}); tilt(r3, 0, 0, G)
ok("arquivo com zero absurdo é ignorado", center(r3, o3) == (CX, CY) and r3.text(o3["deg"]) == "0 graus", r3.text(o3["deg"]))

# janela apagada com o app aberto (tecla lateral): um unlisten, estado liberado
r2.msgs.clear(); st = r2.e.u32(r2.win + 16); r2.freed.clear(); r2.e.call(A["obj_del"], r2.scr)
ok("janela apagada: desliga uma vez e libera o estado", r2.msgs == [(1, 0)] and st in r2.freed and r2.users == r2.stock, (r2.msgs, r2.users))

# hub sem acelerômetro: nada ligado, nada desligado
r4, o4 = opened(mask=0x80000040); r4.run(300)
ok("sem acelerômetro: avisa e não liga nada", r4.text(o4["state"]) == "Sensor indisponivel" and not r4.msgs and r4.hidden(o4["bubble"]), (r4.text(o4["state"]), r4.msgs))
r4.click(o4["zero"]); r4.gesture(2); ok("  Zerar não grava e sair não desliga nada", not r4.msgs and not r4.writes, (r4.msgs, r4.writes))

# listen que falha: nunca um unlisten
r5 = SensorRig(F3X); ev = []
r5.e.hook(0x2c0f036c, lambda em: ev.append(("listen", em.arg(0))) or 1); r5.e.hook(0x2c0f03f0, lambda em: ev.append(("unlisten", em.arg(0))) or 0)
r5.open(); o5 = app(r5); r5.run(300); txt = r5.text(o5["state"]); r5.gesture(2)
ok("listen recusado: avisa e não faz unlisten na saída", ev == [("listen", 0)] and txt == "Sensor indisponivel", (ev, txt))

# registros de outro sensor não mexem na bolha
r6, o6 = opened(); tilt(r6, 0, 0, G); r6.feed(6, struct.pack("<i", 72).ljust(24, b"\0")); r6.feed(3, fl(-5, 5).ljust(16, b"\0")); r6.run(500)
ok("registros de outro sensor são ignorados", center(r6, o6) == (CX, CY) and r6.text(o6["deg"]) == "0 graus", r6.text(o6["deg"]))

print("%d/%d" % (sum(res), len(res))); sys.exit(0 if all(res) else 1)
