# SPDX-License-Identifier: Apache-2.0
"""Converte o resumo do app Contador (/user/contador.txt da Galaxy Fit3) em CSV. Formato em docs/contador.md.

    python tools/contador_csv.py contador.txt [saida.csv]

Sem `saida.csv`, grava ao lado: contador.csv. Colunas: treino, serie, repeticoes, bpm_medio, bpm_maximo, duracao_s (BPM vazio = sem leitura).
Só usa a biblioteca padrão do Python 3. Não altera o arquivo de entrada."""
import csv, os, sys

CABECALHO = "CNT1"
CAMPOS = (("T", "treino"), ("S", "serie"), ("R", "repeticoes"), ("M", "bpm_medio"), ("X", "bpm_maximo"), ("D", "duracao_s"))


def ler(texto):
    """texto do arquivo -> lista de séries (dicionários com as colunas acima, inteiros; BPM 0 vira None)"""
    linhas = texto.replace("\r\n", "\n").split("\n")
    if linhas[0] != CABECALHO: raise ValueError("não começa com %s: não é um resumo do Contador (ou é de outra versão)" % CABECALHO)
    series = []
    for n, l in enumerate(linhas[1:], 2):
        if not l.strip(): continue
        v = {}
        for tok in l.split():
            if len(tok) < 2 or not tok[0].isalpha() or not tok[1:].isdigit(): raise ValueError("linha %d: pedaço inválido %r" % (n, tok))
            v[tok[0]] = int(tok[1:])                                # letras desconhecidas são aceitas e ignoradas (versões futuras podem acrescentar campos)
        falta = [k for k, _ in CAMPOS if k not in v]
        if falta: raise ValueError("linha %d: faltam %s" % (n, ", ".join(falta)))
        s = {nome: v[k] for k, nome in CAMPOS}
        for b in ("bpm_medio", "bpm_maximo"):
            if not s[b]: s[b] = None
        series.append(s)
    return series


def gravar_csv(series, caminho):
    with open(caminho, "w", newline="", encoding="utf-8") as f:
        c = csv.writer(f); c.writerow([nome for _, nome in CAMPOS])
        for s in series: c.writerow(["" if s[nome] is None else s[nome] for _, nome in CAMPOS])


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3): sys.exit(__doc__)
    try:
        series = ler(open(sys.argv[1], encoding="ascii").read())
    except (OSError, ValueError, UnicodeDecodeError) as e: sys.exit("%s: %s" % (sys.argv[1], e))
    saida = sys.argv[2] if len(sys.argv) == 3 else os.path.splitext(sys.argv[1])[0] + ".csv"
    gravar_csv(series, saida)
    treinos = sorted({s["treino"] for s in series})
    print("%s: %d séries em %d treinos -> %s" % (sys.argv[1], len(series), len(treinos), saida))
    for t in treinos:
        ss = [s for s in series if s["treino"] == t]
        print("   treino %d: %s" % (t, ", ".join("%d reps" % s["repeticoes"] for s in ss)))
