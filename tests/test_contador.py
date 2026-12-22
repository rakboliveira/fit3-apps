# SPDX-License-Identifier: Apache-2.0
"""Contador de repetições no código real do firmware (emulador do fit3-toolkit): acelerômetro e batimentos ligados juntos, N repetições sintéticas contam N (rosca, que só
gira a gravidade, e agachamento, que sobe e desce) em taxas diferentes, ruído e tremor não contam, a série fecha pelo botão e pela pausa, o resumo em /user/contador.txt
é lido pelo script do PC, e todas as saídas fazem um unlisten por listen.
    python -I tests/test_contador.py [build/contador.f3x]"""
import math, os, random, re, struct, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sensor_rig import SensorRig, T, A, fl
sys.path.insert(0, os.path.join(T.REPO, "tools")); import contador_csv, contador_sim

F3X = sys.argv[1] if len(sys.argv) > 1 else T.f3x_path("contador")
G = 9.80665; PATH = "/user/contador.txt"
res = []; ok = lambda n, c, o="": (res.append(bool(c)), print("%s %s %s" % ("PASS" if c else "FAIL", n, "" if c else o)))
LINHA = re.compile(r"^T\d+ S\d+ R\d+ M\d+ X\d+ D\d+$")


# ---- sinais sintéticos: [(ms, x, y, z)] em m/s² ----
def sinal(tipo, n, periodo=2.5, hz=50, antes=2.0, depois=2.0, ruido=0.1, seed=1):
    rnd = random.Random(seed); out = []; dt = 1000 / hz; total = antes + n * periodo + depois; k = 0
    while k * dt <= total * 1000:
        t = k * dt / 1000; u = t - antes; ativo = 0 <= u <= n * periodo; ph = 2 * math.pi * u / periodo if ativo else 0
        if tipo == "rosca":                                        # o antebraço gira 0 -> 120 graus e volta: a gravidade troca de eixo, o módulo fica 1 g
            th = 1.05 * (1 - math.cos(ph)); v = (G * math.sin(th), 0.0, G * math.cos(th))
        elif tipo == "agacha":                                     # a mão desce 50 cm e volta: a = -A w² cos(wt), com A = 0,25 m
            w = 2 * math.pi / periodo; v = (0.0, 0.0, G - (0.25 * w * w * math.cos(ph) if ativo else 0))
        elif tipo == "parado": v = (0.0, 0.0, G)
        elif tipo == "ruido": v = (rnd.uniform(-0.8, 0.8), rnd.uniform(-0.8, 0.8), G + rnd.uniform(-0.8, 0.8))
        elif tipo == "tremor": v = (0.3 * math.sin(2 * math.pi * 9 * t), 0.3 * math.cos(2 * math.pi * 9 * t), G)
        elif tipo == "virar":                                      # vira o pulso uma vez e fica: não é repetição
            th = min(1.0, max(0.0, u / 0.6)) * math.pi / 2 if u > 0 else 0; v = (G * math.sin(th), 0.0, G * math.cos(th))
        out.append((round(k * dt), *(c + rnd.gauss(0, ruido) for c in v))); k += 1
    return out


def preparo(n, mov, antes_s, ang, periodo=2.5, seed=20):
    """N roscas que começam em 8 s, depois de um preparo `antes_s` segundos antes: mov = "passo" (o pulso sai de `ang` rad e fica em 0) ou "vai-volta" (vai a `ang` e volta em 1,2 s)"""
    rnd = random.Random(seed); out = []; k = 0; t0 = 8.0
    while k * 20 <= (t0 + n * periodo + 3) * 1000:
        t = k / 50; u = t - t0; a = t - (t0 - antes_s); th = 0.0
        if mov == "passo": th = ang if a < 0 else ang * (1 - a / 0.6) if a < 0.6 else 0.0
        elif 0 <= a <= 1.2: th = ang * math.sin(math.pi * a / 1.2)
        if 0 <= u <= n * periodo: th += 1.05 * (1 - math.cos(2 * math.pi * u / periodo))
        out.append((k * 20, *(c + rnd.gauss(0, 0.1) for c in (G * math.sin(th), 0.0, G * math.cos(th))))); k += 1
    return out


def com_vibracao(am, cada=1.25, dur=0.15):
    """rajadas de ±15 m/s² alternando a cada leitura, como o motor sacudindo o sensor"""
    out = []
    for i, (t, x, y, z) in enumerate(am):
        s = t / 1000
        if s % cada < dur: q = 15 if i % 2 else -15; x, y, z = x + q, y - q, z + q
        out.append((t, x, y, z))
    return out


def acc(v): return fl(*v).ljust(32, b"\0")
def hr(b): return struct.pack("<i", b).ljust(24, b"\0")


def play(r, am, bpm=None, feed0=None, depois=0):
    """toca as leituras no ritmo do tick do app (50 ms): cada leitura entra antes do tick em que ela já aconteceu. bpm: um valor por segundo (int ou função de ms)."""
    base = r.tick; i = 0; fim = base + am[-1][0] + 50 + depois; nb = 0
    while r.tick < fim:
        alvo = r.tick + 50
        while i < len(am) and base + am[i][0] <= alvo:
            (feed0 or (lambda d: r.feed(0, d)))(acc(am[i][1:])); i += 1
        if bpm is not None and alvo - base >= nb * 1000:
            r.feed(6, hr(bpm(alvo - base) if callable(bpm) else bpm)); nb += 1
        r.run(50)


def app(r):
    k = r.children(r.root); return dict(serie=k[0], reps=k[1], unit=k[2], bpm=k[3], state=k[4], end=k[5])


def opened(**kw):
    r = SensorRig(F3X, **kw); r.open(); return r, app(r)


def sim(am): return len(contador_sim.contar([(t, *(round(c * 1000) for c in v)) for t, *v in am])[1])
def motors(r, i): return r.calls.count(("motor", i, 1))
def big(r): return all(len(w) <= 4096 for w in r.writes)


# ---- abrir ----
r, o = opened()
ok("abrir liga o acelerômetro e os batimentos, uma vez cada", r.msgs == [(0, 0), (0, 6)], r.msgs)
r.run(300)
ok("sem leitura: espera, 'Serie 1', 0 repetições, '-- bpm'", (r.text(o["state"]), r.text(o["serie"]), r.text(o["reps"]), r.text(o["bpm"])) == ("Esperando leitura", "Serie 1", "0", "-- bpm"),
   (r.text(o["state"]), r.text(o["serie"]), r.text(o["reps"]), r.text(o["bpm"])))
ok("a tela fica acesa pela chamada do próprio firmware", r.awake > 0)

# ---- nada conta: parado, ruído, tremor, virar o pulso uma vez ----
for tipo in ("parado", "ruido", "tremor", "virar"):
    rv, ov = (r, o) if tipo != "virar" else opened()             # "virar" termina com o pulso virado: num rig à parte, para a rosca seguinte começar da posição dela
    am = sinal(tipo, 0, antes=12); play(rv, am)
    ok("%s: nenhuma repetição (o simulador do PC concorda)" % tipo, rv.text(ov["reps"]) == "0" and sim(am) == 0, (rv.text(ov["reps"]), sim(am)))
ok("  e o aviso pede para começar", r.text(o["state"]) == "Comece a serie", r.text(o["state"]))

# ---- rosca: 10 repetições, BPM ao vivo ----
r.calls.clear(); r.writes.clear(); am = sinal("rosca", 10)
play(r, am, bpm=lambda ms: 90 if ms < 15000 else 110)
ok("rosca (só gira a gravidade): 10 repetições", r.text(o["reps"]) == "10", r.text(o["reps"]))
ok("  o simulador do PC conta igual", sim(am) == 10, sim(am))
ok("  uma vibração curta por repetição", motors(r, 1) == 10, r.calls)
ok("  BPM ao vivo", r.text(o["bpm"]) == "110 bpm" and r.text(o["unit"]) == "repeticoes", (r.text(o["bpm"]), r.text(o["unit"])))
ok("  nada gravado com a série aberta", not r.writes, len(r.writes))

# ---- a pausa fecha a série ----
r.calls.clear(); play(r, sinal("parado", 0, antes=12))
for _ in range(150):
    if r.writes: break
    r.run(100)
f = r.files.get(PATH, b"").decode("ascii", "replace"); ln = f.split("\n")
ok("20 s sem repetição: fecha com três pulsos e grava uma vez", motors(r, 4) == 1 and len(r.writes) == 1, (r.calls, len(r.writes)))
ok("  arquivo 'CNT1' + uma linha no formato", ln[0] == "CNT1" and LINHA.match(ln[1]) and f.endswith("\n") and len(ln) == 3, f)
ok("  treino 1, série 1, 10 repetições, BPM entre 90 e 110, máximo 110", ln[1].startswith("T1 S1 R10 ") and " X110 " in ln[1] and 90 <= int(ln[1].split()[3][1:]) <= 110, ln[1])
ok("  duração ~ 9,5 ciclos de 2,5 s", 22 <= int(ln[1].split()[5][1:]) <= 26, ln[1])
ok("  tela: 'Serie 2', 0 repetições, 'Serie 1 salva'", (r.text(o["serie"]), r.text(o["reps"]), r.text(o["state"])) == ("Serie 2", "0", "Serie 1 salva"),
   (r.text(o["serie"]), r.text(o["reps"]), r.text(o["state"])))

# ---- agachamento a 25 Hz, fechado pelo botão ----
r.calls.clear(); am = sinal("agacha", 8, hz=25, seed=2); play(r, am, bpm=100)
ok("agachamento (sobe e desce, ~0,16 g) a 25 Hz: 8 repetições", r.text(o["reps"]) == "8" and sim(am) == 8, (r.text(o["reps"]), sim(am)))
r.click(o["end"]); r.run(100); ln = r.files[PATH].decode().split("\n")
ok("o botão fecha a série: três pulsos, segunda linha 'T1 S2 R8 M100 X100'", motors(r, 4) == 1 and len(r.writes) == 2 and ln[2].startswith("T1 S2 R8 M100 X100 "), (r.calls, ln))
ok("  'Serie 3' e 'Serie 2 salva'", (r.text(o["serie"]), r.text(o["state"])) == ("Serie 3", "Serie 2 salva"), (r.text(o["serie"]), r.text(o["state"])))
nw = len(r.writes); r.click(o["end"]); r.run(100)
ok("botão sem repetição: avisa e não grava", len(r.writes) == nw and r.text(o["state"]) == "Nenhuma repeticao", (len(r.writes), r.text(o["state"])))

# ---- a mesma série em taxas diferentes, e com o motor sacudindo ----
for hz in (100, 12.5):
    rr, oo = opened(); am = sinal("rosca", 6, hz=hz, seed=3); play(rr, am)
    ok("rosca de 6 a %g Hz: 6 repetições" % hz, rr.text(oo["reps"]) == "6" and sim(am) == 6, (rr.text(oo["reps"]), sim(am)))
rr, oo = opened(); am = com_vibracao(sinal("rosca", 8, hz=100, seed=4)); play(rr, am)
ok("rosca de 8 com rajadas de vibração no sensor: 8", rr.text(oo["reps"]) == "8" and sim(am) == 8, (rr.text(oo["reps"]), sim(am)))
rr, oo = opened(); am = sinal("rosca", 12, periodo=1.2, seed=5); play(rr, am)
ok("rosca rápida (1,2 s por repetição): 12", rr.text(oo["reps"]) == "12" and sim(am) == 12, (rr.text(oo["reps"]), sim(am)))

# ---- o começo de uma série de verdade: pegar o peso, mudar de posição, ritmo lento ----
for antes_s in (2, 6):
    for ang in (1.2, -1.2):
        rr, oo = opened(); am = preparo(8, "passo", antes_s, ang); play(rr, am)
        ok("pulso muda de posição %d s antes (%+.1f rad) e 8 roscas: 8" % (antes_s, ang), rr.text(oo["reps"]) == "8" and sim(am) == 8, (rr.text(oo["reps"]), sim(am)))
for per in (6, 8):
    rr, oo = opened(); am = sinal("rosca", 6, periodo=per, seed=21); play(rr, am)
    ok("roscas lentas (%d s cada): 6" % per, rr.text(oo["reps"]) == "6" and sim(am) == 6, (rr.text(oo["reps"]), sim(am)))
rr, oo = opened(); am = preparo(8, "vai-volta", 3, -1.57); play(rr, am)
ok("virar o pulso e voltar 3 s antes, no sentido contrário ao da rosca: 8", rr.text(oo["reps"]) == "8" and sim(am) == 8, (rr.text(oo["reps"]), sim(am)))
rr, oo = opened(); am = preparo(8, "vai-volta", 3, 1.57); play(rr, am)
ok("limite conhecido: virar e voltar 3 s antes, no mesmo sentido da rosca, conta 1 a mais (9)", rr.text(oo["reps"]) == "9" and sim(am) == 9, (rr.text(oo["reps"]), sim(am)))

# ---- calibração: gravação do Explorador -> explorador_leitor -> contador_sim ----
import explorador_leitor
d = tempfile.mkdtemp(); am = sinal("rosca", 3, hz=25, seed=22); words = []
for t, x, y, z in am: words += [t] + list(struct.unpack("<3I", struct.pack("<3f", x, y, z)))
binf = struct.pack("<I8B2H4I", 0x31505845, 0, 32, 3, 0, 1, 2, 0, 1, 0, len(am), am[0][0], am[-1][0], len(am), 0) + struct.pack("<%dI" % len(words), *words)
open(os.path.join(d, "exp01.bin"), "wb").write(binf); explorador_leitor.processar(os.path.join(d, "exp01.bin"))
ok("gravação sintética do Explorador -> CSV -> contador_sim: 3 repetições", len(contador_sim.contar(contador_sim.ler_serie(os.path.join(d, "exp01-serie.csv")))[1]) == 3)

# ---- uma repetição solta não vira série pela pausa ----
rr, oo = opened(); play(rr, sinal("rosca", 1, seed=6)); one = rr.text(oo["reps"]); play(rr, sinal("parado", 0, antes=21))
ok("1 repetição e pausa: descartada, nada gravado, continua 'Serie 1'", one == "1" and not rr.writes and rr.text(oo["serie"]) == "Serie 1" and rr.text(oo["reps"]) == "0", (one, rr.writes, rr.text(oo["serie"])))

# ---- BPM fora da faixa é ignorado ----
rr, oo = opened(); rr.run(200); rr.feed(6, hr(0)); rr.feed(6, hr(250)); rr.run(200)
ok("BPM 0 e 250 ignorados: '-- bpm'", rr.text(oo["bpm"]) == "-- bpm", rr.text(oo["bpm"]))
rr.feed(6, hr(72)); rr.run(100); ok("BPM 72 aparece", rr.text(oo["bpm"]) == "72 bpm", rr.text(oo["bpm"]))
rr.run(11000); ok("  e some depois de 10 s sem leitura", rr.text(oo["bpm"]) == "-- bpm", rr.text(oo["bpm"]))

# ---- o script do PC lê o arquivo gravado ----
txt = r.files[PATH].decode("ascii"); s = contador_csv.ler(txt)
ok("contador_csv lê as duas séries", [(x["treino"], x["serie"], x["repeticoes"], x["bpm_maximo"]) for x in s] == [(1, 1, 10, 110), (1, 2, 8, 100)], s)
d = tempfile.mkdtemp(); p = os.path.join(d, "c.csv"); contador_csv.gravar_csv(s, p); csvl = open(p, encoding="utf-8").read().splitlines()
ok("  e grava o CSV", csvl[0] == "treino,serie,repeticoes,bpm_medio,bpm_maximo,duracao_s" and csvl[2].startswith("1,2,8,100,100,") and len(csvl) == 3, csvl)
try: contador_csv.ler("XYZ\nT1"); bad = False
except ValueError: bad = True
ok("  e recusa um arquivo de outro formato", bad)
ok("  sem BPM vira vazio no CSV", contador_csv.ler("CNT1\nT2 S1 R5 M0 X0 D20\n")[0]["bpm_medio"] is None)

# ---- sair pelo gesto de voltar com a série aberta: grava sem vibrar, um unlisten de cada ----
r.calls.clear(); play(r, sinal("rosca", 3, seed=7)); st = r.e.u32(r.win + 16); r.freed.clear(); nw = len(r.writes); r.gesture(2)
ln = r.files[PATH].decode().split("\n")
ok("voltar com 3 repetições abertas: grava a série 3, sem os três pulsos", len(r.writes) == nw + 1 and ln[3].startswith("T1 S3 R3 ") and motors(r, 4) == 0, (ln, r.calls))
ok("  libera o estado", st in r.freed and not r.e.u32(r.win + 16), r.freed)
ok("  desliga 0 e 6 uma vez cada", sorted(r.msgs) == sorted([(0, 0), (0, 6), (1, 0), (1, 6)]) and len(r.msgs) == 4, r.msgs)
ok("  os usuários do próprio relógio ficam como estavam", r.users == r.stock, r.users)
ok("  toda gravação com no máximo 4 KB", big(r))

# ---- reabrir: o próximo treino continua o arquivo ----
r2, o2 = opened(files={PATH: r.files[PATH]}); play(r2, sinal("rosca", 4, seed=8)); r2.click(o2["end"]); r2.run(100)
ln = r2.files[PATH].decode().split("\n")
ok("reabrir: as séries antigas ficam e a nova é do treino 2", ln[1].startswith("T1 S1 ") and ln[4].startswith("T2 S1 R4 ") and len(ln) == 6, ln)

# ---- arquivo cheio: sai o treino mais antigo, nunca passa de 2 KB ----
velho, t, sr = "CNT1\n", 1, 1
while True:
    l = "T%d S%d R12 M120 X150 D40\n" % (t, sr)
    if len(velho) + len(l) > 2048: break
    velho += l; sr += 1
    if sr > 25: t, sr = t + 1, 1
n2 = velho.count("\nT2 "); tmax = t if sr > 1 else t - 1
r3, o3 = opened(files={PATH: velho.encode()}); play(r3, sinal("rosca", 4, seed=9)); r3.click(o3["end"]); r3.run(100)
f = r3.files[PATH].decode(); ts = [l.split()[0] for l in f.split("\n")[1:] if l]
ok("arquivo cheio (%d bytes): tira o treino 1 inteiro e acrescenta o seguinte" % len(velho), len(f) <= 2048 and "T1" not in ts and ts[-1] == "T%d" % (tmax + 1) and ts.count("T2") == n2, (len(f), ts[:3], ts[-2:]))
r4, o4 = opened(files={PATH: b"lixo qualquer\x00\xff"}); play(r4, sinal("rosca", 2, seed=10)); r4.click(o4["end"]); r4.run(100)
ok("arquivo de outro formato: recomeça em 'CNT1' com o treino 1", r4.files[PATH].decode().split("\n")[:2] == ["CNT1", r4.files[PATH].decode().split("\n")[1]] and r4.files[PATH].startswith(b"CNT1\nT1 S1 R2 "), r4.files[PATH])
r5, o5 = opened(files={PATH: b"CNT1\nT7 S1 R5 M0 X0 D20\nT7 S2 R"}); play(r5, sinal("rosca", 2, seed=11)); r5.click(o5["end"]); r5.run(100)
ok("linha cortada no fim é descartada; o treino seguinte é o 8", r5.files[PATH] .startswith(b"CNT1\nT7 S1 R5 M0 X0 D20\nT8 S1 R2 "), r5.files[PATH])

# ---- janela apagada (tecla lateral) com 1 repetição aberta: não grava, um unlisten de cada ----
r6, o6 = opened(); play(r6, sinal("rosca", 1, seed=12)); r6.msgs.clear(); st = r6.e.u32(r6.win + 16); r6.freed.clear(); r6.e.call(A["obj_del"], r6.scr)
ok("janela apagada: desliga 0 e 6 uma vez, libera, 1 repetição não é gravada", sorted(r6.msgs) == [(1, 0), (1, 6)] and st in r6.freed and not r6.writes and r6.users == r6.stock, (r6.msgs, r6.writes))

# ---- hub sem acelerômetro: só os batimentos ----
r7, o7 = opened(mask=0x80000040); r7.feed(6, hr(80)); r7.run(300)
ok("sem acelerômetro: avisa, liga só o 6 e mostra o BPM", r7.text(o7["state"]) == "Sensor indisponivel" and r7.msgs == [(0, 6)] and r7.text(o7["bpm"]) == "80 bpm", (r7.text(o7["state"]), r7.msgs))
r7.click(o7["end"]); r7.gesture(2); ok("  botão não grava; sair desliga só o 6", r7.msgs == [(0, 6), (1, 6)] and not r7.writes and r7.users == r7.stock, (r7.msgs, r7.writes))

# ---- hub sem batimentos: conta do mesmo jeito ----
r8, o8 = opened(mask=0x80000001); am = sinal("rosca", 5, seed=13); play(r8, am); r8.click(o8["end"]); r8.run(100)
ok("sem batimentos: conta 5, '-- bpm', grava M0 X0", r8.msgs == [(0, 0)] and r8.text(o8["bpm"]) == "-- bpm" and b"R5 M0 X0 " in r8.files.get(PATH, b""), (r8.msgs, r8.files.get(PATH)))
r8.gesture(2); ok("  sair desliga só o 0", r8.msgs == [(0, 0), (1, 0)] and r8.users == r8.stock, r8.msgs)

# ---- listen recusado: do 6 (conta mesmo assim) e do 0 ----
r9 = SensorRig(F3X); ev = []; cbs = {}
r9.e.hook(0x2c0f036c, lambda em: ev.append(("listen", em.arg(0))) or cbs.update({em.arg(0): em.arg(1)}) or (1 if em.arg(0) == 6 else 0))
r9.e.hook(0x2c0f03f0, lambda em: ev.append(("unlisten", em.arg(0))) or 0)
r9.open(); o9 = app(r9)
def direto(d): r9.e.write(0x205e0000, bytes([0]) + bytes(7) + d.ljust(48, b"\0")); r9.e.call(cbs[0], 0x205e0000)
play(r9, sinal("rosca", 4, seed=14), feed0=direto); n9 = r9.text(o9["reps"]); r9.gesture(2)
ok("listen do 6 recusado: conta 4 e sai com unlisten só do 0", n9 == "4" and ev == [("listen", 0), ("listen", 6), ("unlisten", 0)] and b"R4 M0 X0 " in r9.files.get(PATH, b""), (ev, r9.files.get(PATH)))
r10 = SensorRig(F3X); ev = []
r10.e.hook(0x2c0f036c, lambda em: ev.append(("listen", em.arg(0))) or (1 if em.arg(0) == 0 else 0)); r10.e.hook(0x2c0f03f0, lambda em: ev.append(("unlisten", em.arg(0))) or 0)
r10.open(); o10 = app(r10); r10.run(300); txt = r10.text(o10["state"]); r10.gesture(2)
ok("listen do 0 recusado: avisa, e só o 6 é desligado", txt == "Sensor indisponivel" and ev == [("listen", 0), ("listen", 6), ("unlisten", 6)], (txt, ev))

ok("nenhuma gravação passou de 4 KB em nenhum teste", all(big(x) for x in (r, r2, r3, r4, r5, r6, r7, r8, r9, r10)))
print("%d/%d" % (sum(res), len(res))); sys.exit(0 if all(res) else 1)
