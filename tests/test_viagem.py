# SPDX-License-Identifier: Apache-2.0
"""App Viagem no código real do firmware (emulador do fit3-toolkit), com o roteiro FICTÍCIO de tests/fixtures/viagem_exemplo.json passado pelo tools/viagem_export.py:
leitura dos arquivos, rolagem, troca de dia, detalhe, minimapa (pontos dentro da área e iguais aos do export), fusos com a hora simulada, a chave que desliga a hora,
arquivos ausentes, corrompidos ou de outro dia sem travar, nenhum sensor ligado, nenhuma gravação, tudo liberado ao sair.
    python -I tests/test_viagem.py [build/viagem.f3x]"""
import os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sensor_rig import SensorRig, T, A
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2
sys.path.insert(0, os.path.join(T.REPO, "tools")); import viagem_export as X

F3X = sys.argv[1] if len(sys.argv) > 1 else T.f3x_path("viagem")
FIX = os.path.join(T.REPO, "tests", "fixtures", "viagem_exemplo.json")
RTC, SCROLL_Y, SET_POS, SET_SIZE, SET_BG = 0x2c0cb8f4, 0x27be64, 0x277a24, 0x277b2c, 0x27d53c
C_CARD, C_NEXT, C_A, C_SERVE = 0x2124, 0x1b28, 0x7e5f, 0xff2a
MAP_S, PT_D = 232, 26
cl = lambda s, n=15: s if len(s) <= n else s[:n - 3] + "..."                 # o corte do app (clip)
res = []; ok = lambda n, c, o="": (res.append(bool(c)), print("%s %s %s" % ("PASS" if c else "FAIL", n, "" if c else o)))


def dados(hora=True):
    out = os.path.join(T.BUILD, "viagem_teste_%d" % hora)
    files, info, rep = X.export(FIX, out, hora)
    return {"/user/" + k: v for k, v in files.items()}


class VRig(SensorRig):
    """SensorRig com a hora do RTC simulada e um registro de posições, tamanhos, cores e rolagens de todos os objetos"""
    def __init__(self, files, clock=None):
        super().__init__(F3X, files=files); self.clock = clock; self.rtc_calls = 0; self.xy = {}; self.size = {}; self.bg = {}; self.scrolls = []
        def rtc(em):
            self.rtc_calls += 1
            if self.clock is not None:
                y, mo, d, h, mi = self.clock; v = [0, 0, mi, h, d, mo, y, 3, 0]
                self.e.write(em.arg(0), b"".join(x.to_bytes(4, "little", signed=True) for x in v))
            return 0
        self.e.hook(RTC, rtc)
        s32 = lambda v: v - (1 << 32) if v >> 31 else v
        def rec(d, two):
            def f(uc, a, n, _):
                o = uc.reg_read(UC_ARM_REG_R0); d[o] = (s32(uc.reg_read(UC_ARM_REG_R1)), s32(uc.reg_read(UC_ARM_REG_R2))) if two else uc.reg_read(UC_ARM_REG_R1) & 0xffff
            return f
        def sc(uc, a, n, _): self.scrolls.append(s32(uc.reg_read(UC_ARM_REG_R1)))
        for b in (0x2c000000, 0x0c000000):
            for off, fn in ((SET_POS, rec(self.xy, 1)), (SET_SIZE, rec(self.size, 1)), (SET_BG, rec(self.bg, 0)), (SCROLL_Y, sc)):
                self.e.uc.hook_add(UC_HOOK_CODE, fn, begin=b + off, end=b + off)
    def go(self, ms=100): self.run(ms)
    def txt(self): return self.alltext(self.root)
    def find(self, t, under=None):
        """o objeto clicável que tem um rótulo com o texto t (a linha ou a pílula)"""
        for o in self.walk(under or self.root):
            for c in self.children(o):
                if self.e.u32(c) == 0x2c388a94 and self.text(c) == t: return o
        raise AssertionError("sem %r em %r" % (t, self.txt()))
    def walk(self, o):
        yield o
        for c in self.children(o): yield from self.walk(c)
    def tap(self, t, ms=100): self.click(self.find(t)); self.go(ms); self.glyphs()
    def glyphs(self):
        """todo texto na tela só com ASCII 0x20..0x7a: as fontes da pulseira não têm outros glifos (sem '\\n' também)"""
        bad = [x for x in self.txt() if any(not 0x20 <= ord(c) <= 0x7a for c in x)]
        if bad: raise AssertionError("glifo fora das fontes: %r" % bad)
    def back(self, ms=100): self.gesture(2); self.go(ms)
    def rows(self):
        lst = self.children(self.root)[0]; return [c for c in self.children(lst) if self.size.get(c) == (254, 74)]


def opened(files, clock=None):
    r = VRig(files, clock); r.open(); r.go(); return r


D1 = dados(True); D0 = dados(False)

# ---- sem a hora (H|0): lista de dias, nenhum RTC, nenhum sensor, nenhuma gravação ----
r = opened(D0)
t = r.txt()
ok("sem hora: abre na lista de dias", t[0] == "Viagem" and cl("01/03 Porto Ficticio") in t and cl("04/03 Cidade Exemplo") in t, t)
ok("  sem a linha Fusos", "Fusos" not in t, t)
ok("  o RTC nunca é chamado", r.rtc_calls == 0, r.rtc_calls)
ok("  nenhum sensor ligado", r.msgs == [], r.msgs)
ok("  quatro dias, quatro linhas", len(r.rows()) == 4, len(r.rows()))

# troca de dia: dia 1, rolagem e detalhe
r.tap(cl("01/03 Porto Ficticio"))
t = r.txt()
ok("dia 1: título e linha do mapa", t[0] == "01/03 Porto Ficticio" and "Mapa do dia" in t and "5 pontos" in t, t)
ok("  nove itens, na ordem, com horário e número do ponto", [x for x in t if x.startswith(("06:10", "10:30", "11:30", "22:00"))] == ["06:10 - 09:40", "10:30 - 11:00  #1", "11:30 - 13:00  #2", "22:00  #1"], t)
ok("  títulos longos cortados com reticências", cl("Voo FX 100 Origem > Porto Ficticio") in t, t)
rows = r.rows(); ys = sorted(r.xy[o][1] for o in rows)
ok("  lista maior que a tela: rola (última linha em y=%d)" % ys[-1], len(rows) == 10 and ys[-1] + 74 > 402 and r.e.u32(r.children(r.root)[0] + 0x24) & 0x10, ys)
ok("  sem hora, nada destacado nem rolado sozinho", not any(r.scrolls) and all(r.bg.get(o) == C_CARD for o in rows), (r.scrolls, [hex(r.bg.get(o, 0)) for o in rows]))
r.tap("Farol Velho")
t = r.txt()
ok("detalhe: horário, título, lugar, ponto e nota", t[:3] == ["Item 3 de 9", "11:30 - 13:00", "Farol Velho"] and t[3:5] == ["Farol Velho", "Ponto 2 no mapa"] and t[5].startswith("Subida de 120 degraus"), t)
r.back(); ok("voltar do detalhe: o dia", r.txt()[0] == "01/03 Porto Ficticio", r.txt()[:2])
r.tap("Mapa do dia")
t = r.txt()
m = r.children(r.root)[1]
pts = [c for c in r.children(m) if r.size.get(c) == (PT_D, PT_D) and r.alltext(c) != ["N"]]
cent = [(r.xy[c][0] + PT_D // 2, r.xy[c][1] + PT_D // 2) for c in pts]
exp = [tuple(map(int, l.split("|")[1:3])) for l in D1["/user/vg01.dat"].decode().splitlines() if l.startswith("P|")]
ok("mapa: um círculo por ponto, nas posições do export", cent == exp, (cent, exp))
ok("  todos dentro da área de 232 x 232", all(0 <= x < MAP_S and 0 <= y < MAP_S for x, y in cent), cent)
ok("  numerados 1..5", [r.text(r.children(c)[0]) for c in pts] == ["1", "2", "3", "4", "5"], [r.alltext(c) for c in pts])
dots = [c for c in r.children(m) if r.size.get(c) == (4, 4)]
ok("  caminho em pontinhos dentro da área (%d)" % len(dots), 5 < len(dots) <= 60 and all(0 <= r.xy[c][0] and r.xy[c][0] + 4 <= MAP_S and 0 <= r.xy[c][1] and r.xy[c][1] + 4 <= MAP_S for c in dots))
ok("  escala, norte (disco preto com N) e contagem", "500 m" in t and any(r.alltext(c) == ["N"] and r.bg.get(c) == 0 for c in r.children(m)) and "5 pontos, 3 fora do mapa" in t, t)
r.back(); r.back(); ok("voltar duas vezes: lista de dias", r.txt()[0] == "Viagem", r.txt()[:2])

# outro dia: sem pontos; dia com muitos pontos
r.tap(cl("02/03 Porto Ficticio"))
ok("dia 2: sem pontos", "sem pontos" in r.txt(), r.txt())
r.tap("Mapa do dia"); ok("  mapa vazio avisa", "Sem pontos com coordenada" in r.txt() and "0 pontos, 4 fora do mapa" in r.txt(), r.txt())
r.back(); r.back(); r.tap(cl("03/03 Serra Exemplo"))
ok("dia 3: 14 itens", len(r.rows()) == 15, len(r.rows()))
r.tap("Mapa do dia"); m = r.children(r.root)[1]
pts = [c for c in r.children(m) if r.size.get(c) == (PT_D, PT_D) and r.alltext(c) != ["N"]]
cent = [(r.xy[c][0] + PT_D // 2, r.xy[c][1] + PT_D // 2) for c in pts]
ok("  9 pontos, todos dentro da área, escala de 10 km", len(pts) == 9 and all(0 <= x < MAP_S and 0 <= y < MAP_S for x, y in cent) and "10 km" in r.txt(), (cent, r.txt()))
r.back(); r.tap(cl("Castelo de Barro")); ok("  ponto aproximado avisado no detalhe", "Ponto 6 no mapa (aprox.)" in r.txt(), r.txt())

# sair: o gesto na lista de dias fecha o app; tudo liberado, nada gravado, nenhum sensor
r.back(); r.back(); st = r.e.u32(r.win + 16); r.freed.clear(); r.gesture(2)
ok("voltar na lista de dias sai do app e libera o estado", st in r.freed and not r.e.u32(r.win + 16), r.freed)
ok("  os dois arquivos lidos também", len(r.freed) >= 3, r.freed)
ok("  nenhuma gravação e nenhum sensor durante todo o uso", not r.writes and r.msgs == [], (r.writes, r.msgs))

# ---- com a hora (H|1) ----
r = opened(D1, (2030, 3, 1, 11, 40))
t = r.txt()
ok("hora no dia 1: abre direto no roteiro de hoje", t[0] == "01/03 Porto Ficticio", t[:2])
rows = r.rows(); farol = r.find("Farol Velho")
ok("  o item em andamento (11:30-13:00) destacado", r.bg.get(farol) == C_NEXT and sum(r.bg.get(o) == C_NEXT for o in rows) == 1, [hex(r.bg.get(o, 0)) for o in rows])
ok("  e a lista rolada até ele", 174 in r.scrolls and max(r.scrolls) == 174, r.scrolls)
r.clock = (2030, 3, 1, 13, 20); r.go(1100)
ok("  às 13:20 o destaque passa para o almoço", r.bg.get(r.find(cl("Almoco no Mercado Azul"))) == C_NEXT and r.bg.get(farol) == C_CARD)
r.clock = (2030, 3, 1, 23, 0); r.go(1100)
ok("  depois do último item, nada destacado", all(r.bg.get(o) != C_NEXT for o in rows))
r.tap("Mapa do dia"); ok("  o mapa abre", "5 pontos, 3 fora do mapa" in r.txt())
r.back(); r.back(); t = r.txt()
ok("  lista de dias com Fusos e hoje destacado", "Fusos" in t and r.bg.get(r.find(cl("01/03 Porto Ficticio"))) == C_NEXT, t)
r.clock = (2030, 3, 1, 11, 40); r.tap("Fusos"); r.go(1100); t = r.txt()
ok("fusos com a pulseira no Leste: Casa 06:40, Leste 11:40, Norte 10:40", t[:2] == ["Fusos", "01/03/2030"] and [t[i] for i in (4, 7, 10)] == ["06:40", "11:40", "10:40"], t)
ok("  o fuso da pulseira marcado", t[6] == "UTC+2  pulseira" and t[2] == "Casa" and t[3] == "UTC-3", t)
r.tap("Pulseira: Leste"); t = r.txt()
ok("trocar: pulseira no Norte, a mesma hora local vira Casa 07:40 e Leste 12:40", "Pulseira: Norte" in t and t[9] == "UTC+1  pulseira" and [t[i] for i in (4, 7, 10)] == ["07:40", "12:40", "11:40"], t)
r.back(); r.tap(cl("01/03 Porto Ficticio")); ok("  o destaque usa o fuso do dia (Leste 12:40: ainda o farol)", r.bg.get(r.find("Farol Velho")) == C_NEXT)
ok("  nenhum sensor, nenhuma gravação", r.msgs == [] and not r.writes, (r.msgs, r.writes))

r = opened(D1, (2030, 2, 20, 23, 30)); t = r.txt()
ok("antes da viagem: lista de dias, nada destacado", t[0] == "Viagem" and not any(r.scrolls) and all(r.bg.get(o) != C_NEXT for o in r.rows()), t)
r.tap("Fusos"); r.go(1100); t = r.txt()
ok("  pulseira no Casa; virada de dia: Leste 04:30 +1", [t[i] for i in (4, 7, 10)] == ["23:30", "04:30 +1", "03:30 +1"] and t[1] == "20/02/2030", t)

r = opened(D1, (2030, 3, 3, 9, 30)); ok("dia 3 às 9:30: a Vila das Oliveiras destacada", r.txt()[0] == "03/03 Serra Exemplo" and r.bg.get(r.find(cl("Vila das Oliveiras"))) == C_NEXT, r.txt()[:2])
r = opened(D1, (2030, 3, 4, 7, 0)); ok("dia 4 no Casa às 7:00: o trajeto em andamento", r.bg.get(r.find(cl("Pousada > Aeroporto"))) == C_NEXT)

r = opened(D1, None); n0 = r.rtc_calls; r.go(3000)
ok("RTC com valores fora da faixa: hora desligada, a lista abre", r.txt()[0] == "Viagem" and "hora indisponivel" in r.txt(), r.txt())
ok("  e o RTC não é chamado de novo", n0 == 1 and r.rtc_calls == 1, (n0, r.rtc_calls))
r.tap("Fusos"); ok("  fusos sem hora", "Hora indisponivel" in r.txt() and r.txt().count("--:--") == 3, r.txt())
r = VRig(D1, (2030, 13, 1, 10, 0)); r.open(); r.go(); ok("mês 13 também desliga a hora", r.txt()[0] == "Viagem" and r.rtc_calls == 1, r.txt()[:2])

# ---- arquivos ausentes e corrompidos ----
def com(**mud):
    f = dict(D0)
    for k, v in mud.items():
        if v is None: f.pop("/user/%s.dat" % k, None)
        else: f["/user/%s.dat" % k] = v
    return f

r = opened(com(vg00=None)); ok("sem índice: avisa e não trava", r.txt()[:3] == ["Viagem", "Arquivo ausente", "Copie /user/vg00.dat (docs/viagem.md)"], r.txt())
st = r.e.u32(r.win + 16); r.gesture(2); ok("  voltar sai do app", st in r.freed and r.writes == [])
r = opened(com(vg00=b"VG2\nD|01|x\n")); ok("índice de outra versão: avisa", "Indice com erro" in r.txt(), r.txt())
r = opened(com(vg00=b"VG1\nH|1\n")); ok("índice sem dias: avisa", "Indice sem dias" in r.txt(), r.txt())
r = opened(com(vg00=b"x" * 5000)); ok("índice maior que 4 KB: avisa", "Arquivo grande demais" in r.txt(), r.txt())
r = opened(com(vg04=None)); r.tap(cl("04/03 Cidade Exemplo")); ok("dia sem arquivo: avisa qual falta", "Arquivo ausente" in r.txt() and "vg04.dat: confira a copia" in r.txt(), r.txt())
r.back(); ok("  e volta para a lista", r.txt()[0] == "Viagem")
r = opened(com(vg02=D0["/user/vg01.dat"])); r.tap(cl("02/03 Porto Ficticio")); ok("arquivo de outro dia: avisa", "Arquivo de outro dia" in r.txt(), r.txt())
bad = D0["/user/vg01.dat"].replace(b"P|92|", b"P|9x2|")
r = opened(com(vg01=bad)); r.tap(cl("01/03 Porto Ficticio")); ok("número inválido: avisa", "Arquivo com erro" in r.txt(), r.txt())
r = opened(com(vg01=D0["/user/vg01.dat"].replace(b"|0|0|Deixar", b"|7|0|Deixar"))); r.tap(cl("01/03 Porto Ficticio")); ok("item apontando para ponto inexistente: avisa", "Arquivo com erro" in r.txt(), r.txt())
r = opened(com(vg01=D0["/user/vg01.dat"].replace(b"Farol Velho|Farol", "Farol Vélho~{x}|Farol".encode()))); r.tap(cl("01/03 Porto Ficticio"))
ok("bytes fora das fontes viram '?'", "Farol V??lho..." in r.txt(), r.txt())
r = opened(com(vg01=b"")); r.tap(cl("01/03 Porto Ficticio")); ok("arquivo vazio: avisa", "Arquivo vazio" in r.txt(), r.txt())

def home(r):
    for _ in range(3):
        if r.txt()[:1] == ["Viagem"]: return
        r.back()

# campos enormes (cada arquivo ainda com até 4 KB): cortados ou quebrados na tela, sem estourar nada
L = lambda c, n: c * n
v0 = ("VG1\nH|1\nZ|CA|-180|%s\nZ|LE|120|E\nD|01|20300301|CA|%s|%s\n" % (L("B", 300), L("C", 300), L("T", 300))).encode()
v1 = ("VG1|01|20300301|%s|%s\nE|50|%s\nP|10|10|1\nI|0900|1000|S|%s|%s|0|0|%s\n" % (L("C", 300), L("T", 300), L("E", 300), L("X", 300), L("Y", 300), L("N", 1500))).encode()
r = opened({"/user/vg00.dat": v0, "/user/vg01.dat": v1}, (2030, 3, 1, 9, 30)); vivo = True
try:
    t0 = r.txt(); r.tap("Mapa do dia"); r.back(); r.tap(cl("X" * 300)); r.back(); r.back(); t1 = r.txt(); r.tap("Fusos"); t2 = r.txt(); r.back(); r.gesture(2)
except Exception as ex: vivo = False; print("  ", repr(ex))
ok("campos de 300 caracteres no índice e no dia: o app não trava", vivo and t0[0] == "01/03 " + cl("C" * 300, 14) and cl("01/03 " + "C" * 40) in t1, (t0[:2], t1[:2]) if vivo else "")
ok("  e corta nome de fuso longo", vivo and "Pulseira: " + cl("B" * 300, 10) in t2, t2 if vivo else "")

rnd = random.Random(7); vivos = 0; N = 24
for k in range(N):
    nome = rnd.choice(["vg00", "vg01", "vg03"]); d = bytearray(D1["/user/%s.dat" % nome]); modo = k % 4
    if modo == 0: d = d[:rnd.randrange(len(d))]                                    # cortado no meio
    elif modo == 1:
        for _ in range(8): d[rnd.randrange(len(d))] = rnd.randrange(256)           # bytes trocados
    elif modo == 2: d = bytes(rnd.randrange(256) for _ in range(rnd.randrange(1, 300)))   # lixo
    else: d = d.replace(b"\n", b"|", rnd.randrange(1, 6))                           # linhas grudadas
    try:
        r = opened(com(**{nome: bytes(d)}) if nome != "vg00" else dict(D1, **{"/user/vg00.dat": bytes(d)}), (2030, 3, 1, 12, 0))
        for nm in (cl("01/03 Porto Ficticio"), cl("03/03 Serra Exemplo")):
            home(r)
            try: r.tap(nm); r.tap("Mapa do dia")
            except AssertionError: pass
        home(r); st = r.e.u32(r.win + 16); r.gesture(2)
        if st in r.freed and not r.writes and not r.msgs: vivos += 1
        else: print("  corrompido %d: saída sem liberar" % k)
    except Exception as e: print("  corrompido %d (%s, modo %d): %r" % (k, nome, modo, e))
ok("%d arquivos corrompidos ao acaso: nenhum trava o app" % N, vivos == N, vivos)

# janela apagada (tecla lateral) no meio do mapa: libera tudo
r = opened(D1, (2030, 3, 1, 11, 40)); r.tap("Mapa do dia"); st = r.e.u32(r.win + 16); r.freed.clear(); r.e.call(A["obj_del"], r.scr)
ok("janela apagada no mapa: estado e arquivos liberados", st in r.freed and len(r.freed) >= 3 and r.msgs == [], (r.freed, r.msgs))

print("%d/%d" % (sum(res), len(res))); sys.exit(0 if all(res) else 1)
