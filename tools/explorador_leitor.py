# SPDX-License-Identifier: Apache-2.0
"""Lê as gravações do app Explorador (Galaxy Fit3): /user/expNN.bin -> CSV + resumo.

    python tools/explorador_leitor.py exp09.bin [exp03.bin ...]

Para cada arquivo cria, ao lado dele:
  expNN-registros.csv  os registros completos do começo, cada palavra como inteiro, float e hexadecimal
  expNN-serie.csv      a série inteira (tempo em ms desde a primeira leitura + valores principais)
Só usa a biblioteca padrão do Python 3. Não altera os arquivos .bin."""
import csv, os, struct, sys

NOMES = {0: "acelerômetro", 1: "giroscópio", 3: "barômetro", 6: "batimentos", 7: "oxigênio", 8: "variabilidade cardíaca", 9: "pulso bruto", 10: "no pulso", 11: "oxigênio bruto", 12: "uso bruto", 99: "luz"}
FLOAT = {0, 1, 3}                       # sensores cujas palavras principais são float; nos outros são inteiros
CAB = struct.Struct("<I8B2H4I")


def ler(dados):
    if len(dados) < 32: raise ValueError("arquivo curto demais")
    mag, sid, tam, nk, k0, k1, k2, k3, ver, nc, nr, t0, t1, vistos, _ = CAB.unpack_from(dados)
    if mag != 0x31505845: raise ValueError("não é uma gravação do Explorador")
    if ver != 1: raise ValueError("versão de formato %d desconhecida" % ver)
    pal = (tam + 3) // 4; keep = [k0, k1, k2, k3][:nk]
    esperado = 32 + nc * 4 * (1 + pal) + nr * 4 * (1 + nk)
    if len(dados) != esperado: raise ValueError("tamanho %d, esperado %d: arquivo incompleto?" % (len(dados), esperado))
    completos, resumidos, p = [], [], 32
    for _ in range(nc):
        w = struct.unpack_from("<%dI" % (1 + pal), dados, p); p += 4 * (1 + pal); completos.append((w[0], list(w[1:])))
    for _ in range(nr):
        w = struct.unpack_from("<%dI" % (1 + nk), dados, p); p += 4 * (1 + nk); resumidos.append((w[0], list(w[1:])))
    idx = keep or list(range(pal))
    serie = [(t, [w[i] for i in idx]) for t, w in completos] + resumidos
    return {"id": sid, "tam": tam, "idx": idx, "completos": completos, "serie": serie, "inicio": t0, "fim": t1, "vistos": vistos}


inteiro = lambda w: w - (1 << 32) if w >> 31 else w
real = lambda w: struct.unpack("<f", struct.pack("<I", w))[0]


def processar(caminho):
    g = ler(open(caminho, "rb").read()); base = os.path.splitext(caminho)[0]; val = real if g["id"] in FLOAT else inteiro
    with open(base + "-registros.csv", "w", newline="", encoding="utf-8") as f:
        c = csv.writer(f); c.writerow(["registro", "ms", "palavra", "inteiro", "float", "hex"])
        for n, (t, ws) in enumerate(g["completos"]):
            for i, w in enumerate(ws): c.writerow([n, t - g["inicio"], i, inteiro(w), "%.6g" % real(w), "%08x" % w])
    s = g["serie"]
    with open(base + "-serie.csv", "w", newline="", encoding="utf-8") as f:
        c = csv.writer(f); c.writerow(["ms"] + ["palavra_%d" % i for i in g["idx"]])
        for t, ws in s: c.writerow([t - s[0][0]] + [("%.6g" % val(w)) if val is real else val(w) for w in ws])
    dur = (s[-1][0] - s[0][0]) / 1000 if len(s) > 1 else 0
    print("%s: sensor %d (%s), %d leituras em %.1f s%s" % (caminho, g["id"], NOMES.get(g["id"], "?"), len(s), dur, ", %.1f por segundo" % ((len(s) - 1) / dur) if dur else ""))
    for k, i in enumerate(g["idx"]):
        v = [val(ws[k]) for _, ws in s]; print("   palavra %2d: mín %.6g  média %.6g  máx %.6g" % (i, min(v), sum(v) / len(v), max(v)))
    return g


if __name__ == "__main__":
    if len(sys.argv) < 2: sys.exit(__doc__)
    erro = 0
    for a in sys.argv[1:]:
        try: processar(a)
        except (OSError, ValueError) as e: print("%s: %s" % (a, e)); erro = 1
    sys.exit(erro)
