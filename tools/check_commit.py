# SPDX-License-Identifier: Apache-2.0
"""Checagem antes de cada commit (tools/hooks/pre-commit). Recusa o commit se algum arquivo preparado:

- passa de 256 KB;
- tem extensão de firmware, pacote ou binário compilado (.bin, .fwd, .img, .elf, .hex, .f3x, .f3a, .apk, compactados) ou "stock" no nome;
- é binário (tem byte zero) e não é .png;
- começa com a assinatura de um app compilado (F3X1) ou de uma gravação do Explorador (EXP1), ou cita a versão do firmware dentro de um binário;
- contém um endereço Bluetooth (xx:xx:xx:xx:xx:xx) que não seja o exemplo AA:BB:CC:DD:EE:FF ou 00:00:00:00:00:00.

Também dá para rodar à mão: python -I tools/check_commit.py [arquivos...]  (sem argumentos, olha o que está preparado no git)."""
import os, re, subprocess, sys
for _s in (sys.stdout, sys.stderr): _s.reconfigure(encoding="utf-8", errors="replace")

LIMITE = 256 * 1024
PROIBIDAS = {".bin", ".fwd", ".img", ".elf", ".hex", ".f3x", ".f3a", ".apk", ".so", ".zip", ".7z", ".tar", ".gz", ".csv"}
BINARIOS_OK = {".png"}
MAC = re.compile(rb"(?<![0-9A-Fa-f:])(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:])")
MAC_OK = {b"AA:BB:CC:DD:EE:FF", b"00:00:00:00:00:00"}


def problemas(nome, dados):
    out = []; ext = os.path.splitext(nome)[1].lower(); base = os.path.basename(nome).lower()
    if len(dados) > LIMITE: out.append("grande demais (%d KB; limite %d KB)" % (len(dados) // 1024, LIMITE // 1024))
    if ext in PROIBIDAS: out.append("extensão %s não entra no git (firmware, pacote, binário compilado ou dados)" % ext)
    if "stock" in base: out.append('"stock" no nome: parece firmware da Samsung')
    if dados[:4] in (b"F3X1", b"EXP1"): out.append("é um app compilado ou uma gravação de sensor (%s)" % dados[:4].decode())
    binario = b"\0" in dados[:65536]
    if binario and ext not in BINARIOS_OK: out.append("arquivo binário")
    if binario and b"R390XX" in dados: out.append("binário com a versão do firmware dentro")
    if not binario:
        macs = sorted({m.upper() for m in MAC.findall(dados)} - MAC_OK)
        if macs: out.append("endereço Bluetooth %s: use a variável F3_ADDR" % macs[0].decode())
    return out


def preparados():
    nomes = subprocess.run(["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"], capture_output=True, check=True).stdout.split(b"\0")
    for n in filter(None, nomes):
        yield n.decode("utf-8"), subprocess.run(["git", "cat-file", "blob", b":" + n], capture_output=True, check=True).stdout


def main(argv):
    itens = ((f, open(f, "rb").read()) for f in argv) if argv else preparados()
    ruins = [(n, p) for n, d in itens for p in problemas(n, d)]
    for n, p in ruins: print("RECUSADO %s: %s" % (n, p), file=sys.stderr)
    if ruins: print("Commit cancelado pela checagem (tools/check_commit.py).", file=sys.stderr)
    return 1 if ruins else 0


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
