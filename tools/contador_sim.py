# SPDX-License-Identifier: Apache-2.0
"""A detecção de repetições do app Contador, em Python, para calibrar com gravações do acelerômetro feitas pelo Explorador.
Faz exatamente as mesmas contas inteiras de apps/contador/contador.c e lê os #define de lá (TH_MIN, REP_MIN_MS...), que podem ser trocados na linha de comando.

    python tools/explorador_leitor.py exp07.bin                 # cria exp07-serie.csv (sensor 0)
    python tools/contador_sim.py exp07-serie.csv [TH_MIN=1000 REP_MIN_MS=700 ...]

Mostra as séries que o app fecharia (pela pausa ou no fim da gravação) e o instante de cada repetição. Só usa a biblioteca padrão do Python 3."""
import csv, os, re, sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTE = os.path.join(REPO, "apps", "contador", "contador.c")
NOMES = ("TH_MIN", "TH_PCT", "REP_MIN_MS", "REP_GAP_MS", "PAUSE_MS", "MIN_REPS", "CLAMP_A", "TICK_MS")


def constantes(fonte=FONTE):
    txt = open(fonte, encoding="utf-8").read(); k = {}
    for n in NOMES:
        m = re.search(r"^#define %s (-?\d+)" % n, txt, re.M)
        if not m: raise ValueError("%s não encontrado em %s" % (n, fonte))
        k[n] = int(m.group(1))
    return k


def tdiv(a, b):
    """divisão inteira como a do C (trunca para zero)"""
    q = abs(a) // abs(b); return q if (a >= 0) == (b > 0) else -q


class Detector:
    """det_step do contador.c"""
    def __init__(self, k):
        self.k = k; self.init = False; self.phase = 0; self.ax = 0; self.pol = 1; self.fs = [0] * 3; self.ss = [0] * 3; self.band = [0] * 3
        self.peak = self.amp = 0; self.t_move = self.t_rep = self.t_act = 0

    def free(self): self.phase = 0; self.amp = 0

    def step(self, x, now, reps):
        k = self.k
        for a in range(3):
            if not self.init: self.fs[a] = x[a] * 4; self.ss[a] = x[a] * 32
            else: self.fs[a] += x[a] - (self.fs[a] >> 2); self.ss[a] += x[a] - (self.ss[a] >> 5)
            self.band[a] = (self.fs[a] >> 2) - (self.ss[a] >> 5)
        self.init = True
        if self.phase and now - self.t_act > k["REP_GAP_MS"]: self.free()
        if not self.phase:
            best, bv = -1, 0
            for a in range(3):
                s = abs(self.band[a])
                if s > k["TH_MIN"] and s > bv: bv, best = s, a
            if best >= 0: self.ax = best; self.pol = 1 if self.band[best] > 0 else -1; self.phase = 1; self.peak = bv; self.t_move = self.t_act = now
            return False
        s = self.pol * self.band[self.ax]; th = max(k["TH_MIN"], self.amp * k["TH_PCT"] // 100); hit = False
        if self.phase == 1:
            self.peak = max(self.peak, s)
            if s < -th:
                self.phase = 2; self.t_act = now
                if not reps or now - self.t_rep >= k["REP_MIN_MS"]: hit = True; self.t_rep = now; self.amp = self.peak
        elif s > th: self.phase = 1; self.peak = s; self.t_act = now
        return hit


def contar(amostras, k=None):
    """amostras: [(ms, x, y, z)] em milésimos de m/s², em ordem. Devolve (séries, repetições): séries = [(reps, ms_inicio, ms_ultima)] que o app gravaria; repetições = [ms]."""
    k = k or constantes(); d = Detector(k); tick = k["TICK_MS"]; c = k["CLAMP_A"]
    series, reps_t, x, has, reps, t_start, t_last, i = [], [], [0, 0, 0], False, 0, 0, 0, 0
    if not amostras: return series, reps_t
    now = amostras[0][0] - amostras[0][0] % tick + tick
    fim = amostras[-1][0] + tick
    def fechar():
        if reps >= k["MIN_REPS"]: series.append((reps, t_start, t_last))
    while now <= fim:
        lote = []
        while i < len(amostras) and amostras[i][0] <= now: lote.append(amostras[i]); i += 1
        if lote:
            x = [tdiv(sum(max(-c, min(c, a[1 + j])) for a in lote), len(lote)) for j in range(3)]; has = True
        if has and d.step(x, now, reps):
            if not reps: t_start = d.t_move
            reps += 1; t_last = now; reps_t.append(now)
        if reps and now - t_last >= k["PAUSE_MS"]: fechar(); reps = 0; d.free()
        now += tick
    fechar()
    return series, reps_t


def ler_serie(caminho):
    """expNN-serie.csv do explorador_leitor.py (sensor 0): ms, palavra_0..2 em m/s² -> amostras em milésimos"""
    out = []
    with open(caminho, newline="", encoding="utf-8") as f:
        r = csv.reader(f); cab = next(r)
        if cab[:4] != ["ms", "palavra_0", "palavra_1", "palavra_2"]: raise ValueError("esperava as colunas ms, palavra_0, palavra_1, palavra_2 (uma gravação do acelerômetro)")
        for l in r: out.append((int(l[0]), *(round(float(v) * 1000) for v in l[1:4])))
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2: sys.exit(__doc__)
    k = constantes()
    for a in sys.argv[2:]:
        n, _, v = a.partition("=")
        if n not in k or not v.lstrip("-").isdigit(): sys.exit("parâmetro inválido: %s (use NOME=inteiro, com NOME em %s)" % (a, ", ".join(NOMES)))
        k[n] = int(v)
    try: am = ler_serie(sys.argv[1])
    except (OSError, ValueError, IndexError) as e: sys.exit("%s: %s" % (sys.argv[1], e))
    series, reps = contar(am, k)
    print("%s: %d leituras, %.1f s; %d repetições" % (sys.argv[1], len(am), (am[-1][0] - am[0][0]) / 1000 if am else 0, len(reps)))
    print("   parâmetros: " + " ".join("%s=%d" % (n, k[n]) for n in NOMES))
    for j, (r, t0, t1) in enumerate(series, 1): print("   série %d: %d repetições, de %.1f s a %.1f s" % (j, r, t0 / 1000, t1 / 1000))
    print("   repetições em (s): " + " ".join("%.1f" % (t / 1000) for t in reps))
