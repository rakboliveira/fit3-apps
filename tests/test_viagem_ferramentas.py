# SPDX-License-Identifier: Apache-2.0
"""As ferramentas do app Viagem no PC, sem relógio e sem Bluetooth: tools/viagem_export.py (com o roteiro FICTÍCIO de tests/fixtures/viagem_exemplo.json) e as travas de
tools/viagem_enviar.py, com um link falso no lugar do Bluetooth.
    python -I tests/test_viagem_ferramentas.py"""
import json, os, shutil, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import toolkit as T, viagem_export as X, viagem_enviar as E

FIX = os.path.join(T.REPO, "tests", "fixtures", "viagem_exemplo.json")
res = []; ok = lambda n, c, o="": (res.append(bool(c)), print("%s %s %s" % ("PASS" if c else "FAIL", n, "" if c else o)))
OUT = os.path.join(T.BUILD, "viagem_ferramentas")
shutil.rmtree(OUT, ignore_errors=True)

# ---- export ----
files, info, rep = X.export(FIX, OUT)
ok("export: índice e um arquivo por dia", sorted(files) == ["vg00.dat", "vg01.dat", "vg02.dat", "vg03.dat", "vg04.dat"], sorted(files))
ok("  todos com até 4 KB", all(len(v) <= 4096 for v in files.values()))
ok("  só ASCII 0x20..0x7a, '|' e '\\n'", all(b in (10, 0x7c) or 0x20 <= b <= 0x7a for v in files.values() for b in v))
idx = files["vg00.dat"].decode().splitlines()
ok("  índice: versão, hora ligada, os três fusos do JSON", idx[:5] == ["VG1", "H|1", "Z|CA|-180|Casa", "Z|LE|120|Leste", "Z|NO|60|Norte"], idx[:5])
ok("  fuso de cada dia pelo país dos lugares", [l.split("|")[3] for l in idx[5:]] == ["LE", "LE", "NO", "CA"], idx[5:])
d1 = files["vg01.dat"].decode().splitlines()
ok("  só paradas e trajetos (sem seção, nota e link)", sum(l.startswith("I|") for l in d1) == 9, d1)
ok("  lugar repetido vira um ponto só", sum(l.startswith("P|") for l in d1) == 5 and d1[-1].split("|")[6] == "0", d1)
ok("  item sem título leva o nome do lugar", "I|0930||S|Aeroporto Exemplo|Aeroporto Exemplo|0|0|" in files["vg04.dat"].decode(), files["vg04.dat"])
ok("  trajeto com meio e duração na nota", "|L|Mercado > Museu do Mar||-1|0|a pe, 20 min" in files["vg01.dat"].decode())
i2 = info[1]
ok("relatório: lugar sem coordenada listado e fora do mapa", i2["sem_coord"] == ["Loja sem coordenada (Loja Sem Mapa)"] and i2["points"] == 0, i2)
ok("  itens sem lugar listados", info[0]["sem_lugar"] == ["Voo FX 100 Origem > Porto Ficticio", "Mercado > Museu do Mar", "Jantar"], info[0]["sem_lugar"])
ok("  coordenada aproximada marcada", info[2]["aprox"] == ["Castelo de Barro"] and "|5|1|Ponto marcado" in files["vg03.dat"].decode(), info[2])
pts = [tuple(map(int, l.split("|")[1:3])) for f in files.values() for l in f.decode().splitlines() if l.startswith("P|")]
ok("  todos os pontos dentro da área de 232 x 232", all(0 <= x < 232 and 0 <= y < 232 for x, y in pts), pts)
ok("texto: setas, acentos, til e chaves viram ASCII", X.texto("Ação → Porto ~400 m {x} | ç") == "Acao > Porto aprox. 400 m (x) / c", X.texto("Ação → Porto ~400 m {x} | ç"))
ok("  nome em árabe some sem deixar '( )'", X.texto("Loja Exemplo (مثال)") == "Loja Exemplo", X.texto("Loja Exemplo (مثال)"))
xy, px, lab = X.project([(0.0, 0.0)])
for ruim in ({}, {"zones": []}, {"zones": [{"code": "XX", "off": 99999, "name": "x"}]}, {"zones": [{"code": "A", "off": 0, "name": "a"}] * 2}):
    try: X.read_zones(ruim); aceitou = True
    except X.Erro: aceitou = False
    ok("  fusos ausentes ou inválidos recusados: %s" % json.dumps(ruim)[:40], not aceitou)
ok("  um ponto só fica no centro", xy == [(116, 116)] and lab == "100 m", (xy, lab))

# nunca inventar coordenada: lugar sem lat/lng não entra no mapa, nem com o nome de outro lugar
doc = json.load(open(FIX, encoding="utf-8")); doc["places"] = [p for p in doc["places"] if p["id"] != "p-farol"]
tmp = tempfile.mkdtemp(); src = os.path.join(tmp, "x.json"); json.dump(doc, open(src, "w", encoding="utf-8"))
f2, i2, _ = X.export(src, os.path.join(tmp, "user"))
ok("lugar que some do caderno: o item fica sem ponto", i2[0]["points"] == 4 and any("Farol Velho" in x for x in i2[0]["sem_coord"]), i2[0])
for nota in (["x" * 400] * 30,):
    doc = json.load(open(FIX, encoding="utf-8")); doc["days"][2]["items"] = [dict(it, note="y" * 400) for it in doc["days"][2]["items"]]
    json.dump(doc, open(src, "w", encoding="utf-8")); f3, _, r3 = X.export(src, os.path.join(tmp, "user"))
    ok("notas longas demais: cortadas até caber em 4 KB, e o corte relatado", len(f3["vg03.dat"]) <= 4096 and any("cortada" in x for x in r3), (len(f3["vg03.dat"]), r3))

# privacidade: saída dentro do repositório só numa pasta ignorada
for pasta in ("tests/viagem_saida", "docs", "apps/viagem"):
    try: X.export(FIX, os.path.join(T.REPO, pasta)); recusou = False
    except X.Erro: recusou = True
    ok("saída em %s (versionada) é recusada" % pasta, recusou and not os.path.exists(os.path.join(T.REPO, pasta, "vg00.dat")))
ok("saída em local/ é aceita", X.ignored_or_outside(os.path.join(T.REPO, "local", "viagem", "user")))

# ---- envio: só as travas e a ordem, com um link falso ----
ok("enviar --checar aceita a saída do export", E.main(["--checar", "--pasta", OUT]) == 0)
ok("  --teste escolhe só o vg00", [c for c, _ in E.escolher(OUT, teste=True)] == ["/user/vg00.dat"])
ok("  --dia 3 escolhe só o vg03", [c for c, _ in E.escolher(OUT, dia=3)] == ["/user/vg03.dat"])
ok("  todos, com o índice primeiro", [c for c, _ in E.escolher(OUT)][0] == "/user/vg00.dat" and len(E.escolher(OUT)) == 5)
def recusa(nome, dados):
    try: E.checar(nome, dados); return False
    except E.Erro: return True
ok("checagem recusa nome, tamanho, byte fora das fontes e cabeçalho errado",
   recusa("hub/a00.f3x", b"VG1\n") and recusa("vg00.dat", b"VG1\n" + b"x" * 4096) and recusa("vg00.dat", b"") and recusa("vg01.dat", "VG1|01|é".encode())
   and recusa("vg02.dat", files["vg01.dat"]) and recusa("vg00.dat", b"F3X1") and not recusa("vg01.dat", files["vg01.dat"]))

class Link:
    def __init__(self, w): self.w = w
    def close(self): self.w.append("close")
w = []; store = {}
def wf(link, d, c): w.append(("write", c)); store[c] = d
def rr(link, c, lim): w.append(("read", c)); return store.get(c)
E.enviar(lambda: Link(w), E.escolher(OUT), wf, rr, lambda s: None, lambda m: None)
ok("envio: grava, fecha, reconecta, lê de volta, na ordem", [x for x in w if x != "close"][:4] == [("write", "/user/vg00.dat"), ("read", "/user/vg00.dat"), ("write", "/user/vg01.dat"), ("read", "/user/vg01.dat")] and w.count("close") == 10, w)
store.clear(); w.clear()
def rr_ruim(link, c, lim): return b"outro"
try: E.enviar(lambda: Link(w), E.escolher(OUT), wf, rr_ruim, lambda s: None, lambda m: None); parou = False
except E.Erro: parou = True
ok("  leitura diferente: para no primeiro arquivo", parou and [x for x in w if x != "close"] == [("write", "/user/vg00.dat")], w)
try: E.enviar(lambda: Link(w), [("/user/hub/a00.f3x", b"x")], wf, rr, lambda s: None, lambda m: None); passou = True
except E.Erro: passou = False
ok("  caminho fora de /user/vgNN.dat recusado antes de conectar", not passou)
os.environ.pop("F3_ADDR", None)
ok("  sem F3_ADDR não conecta", E.main(["--teste", "--pasta", OUT]) == 1)

shutil.rmtree(tmp, ignore_errors=True)
print("%d/%d" % (sum(res), len(res))); sys.exit(0 if all(res) else 1)
