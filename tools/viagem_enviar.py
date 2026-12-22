# SPDX-License-Identifier: Apache-2.0
"""Envia os arquivos do app Viagem para a pulseira: /user/vg00.dat .. /user/vg99.dat, cada um com até 4 KB. **Escreve no relógio.** Só no PC pareado com ele.

Usa a mesma rotina de gravação do fit3-toolkit (f3_flash.write_file, a do f3x_install.py), mas só aceita esses nomes, só arquivos que passam na checagem abaixo,
e lê cada um de volta para comparar. Gravar fora de /user/hub/ e /user/ota/ NUNCA foi testado num relógio: faça primeiro o teste com um arquivo só.

    PowerShell:  $env:F3_ADDR = "AA:BB:CC:DD:EE:FF"                       # o endereço da sua pulseira; nunca num arquivo do repositório
    python -I tools/viagem_enviar.py --checar                             # só confere os arquivos no PC; não conecta
    python -I tools/viagem_enviar.py --teste                              # 1º teste: envia só o vg00.dat (o índice) e lê de volta
    python -I tools/viagem_enviar.py --dia 13                             # só o vg13.dat
    python -I tools/viagem_enviar.py                                      # todos (vg00 primeiro)
    python -I tools/viagem_enviar.py --pasta outra/pasta                  # padrão: local/viagem/user (saída do viagem_export.py)

Antes: feche o Galaxy Wearable no celular (um cliente por vez) e deixe a pulseira por perto. Um log vai para local/logs/ do toolkit (eventos e tamanhos, nunca o conteúdo)."""
import argparse, os, re, sys, time
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, AQUI)
import toolkit as T

NOME = re.compile(r"vg(\d\d)\.dat")
CAMINHO = re.compile(r"/user/vg\d\d\.dat")
MAX = 4096
PADRAO = os.path.join(T.REPO, "local", "viagem", "user")


class Erro(Exception): pass


def checar(nome, dados):
    """recusa o que o app não aceitaria ou o que não parece um arquivo do Viagem; devolve o caminho no relógio"""
    m = NOME.fullmatch(nome)
    if not m: raise Erro("%s: só vgNN.dat" % nome)
    if not 0 < len(dados) <= MAX: raise Erro("%s: %d bytes (de 1 a %d)" % (nome, len(dados), MAX))
    fora = [b for b in dados if not (b in (10, 13, 0x7c) or 0x20 <= b <= 0x7a)]
    if fora: raise Erro("%s: byte 0x%02x fora das fontes da pulseira (gere de novo com tools/viagem_export.py)" % (nome, fora[0]))
    primeira = dados.split(b"\n", 1)[0].rstrip(b"\r")
    if m.group(1) == "00":
        if primeira != b"VG1": raise Erro("%s: não começa com VG1" % nome)
    elif not primeira.startswith(b"VG1|%s|" % m.group(1).encode()): raise Erro("%s: o cabeçalho não é do dia %s" % (nome, m.group(1)))
    caminho = "/user/" + nome
    if not CAMINHO.fullmatch(caminho): raise Erro("caminho recusado: %s" % caminho)
    return caminho


def escolher(pasta, teste=False, dia=None):
    """[(caminho no relógio, bytes)] na ordem de envio: vg00 primeiro"""
    if not os.path.isdir(pasta): raise Erro("não achei a pasta %s (rode tools/viagem_export.py)" % pasta)
    nomes = sorted(n for n in os.listdir(pasta) if NOME.fullmatch(n))
    if "vg00.dat" not in nomes: raise Erro("falta o vg00.dat em %s" % pasta)
    if teste: nomes = ["vg00.dat"]
    elif dia is not None:
        n = "vg%02d.dat" % dia
        if n not in nomes or dia == 0: raise Erro("não há %s em %s" % (n, pasta))
        nomes = [n]
    out = []
    for n in nomes:
        with open(os.path.join(pasta, n), "rb") as f: d = f.read()
        out.append((checar(n, d), d))
    return out


def enviar(conectar, arquivos, write_file, read_raw, pausa, dizer=print, conferir=True):
    """grava cada arquivo numa sessão, reconecta e lê de volta; para no primeiro erro"""
    pausa(2.2)                                                   # as pausas e a ordem do install() do f3x_install.py
    for caminho, dados in arquivos:
        if not CAMINHO.fullmatch(caminho) or len(dados) > MAX: raise Erro("recusado: %s" % caminho)   # a mesma trava, logo antes de gravar
        dizer("gravando %s (%d bytes)" % (caminho, len(dados)))
        link = conectar()
        try: write_file(link, dados, caminho)
        finally: link.close()
        pausa(2.2)
        if conferir:
            link = conectar()
            try: lido = read_raw(link, caminho, 8192)
            finally: link.close()
            if lido != dados: raise Erro("%s no relógio difere do arquivo do PC: envie de novo" % caminho)
            dizer("  conferido")
            pausa(2.2)
    dizer("%d arquivo(s) enviados. Abra o app Viagem na pulseira." % len(arquivos))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pasta", default=PADRAO); ap.add_argument("--checar", action="store_true", help="só confere os arquivos; não conecta")
    g = ap.add_mutually_exclusive_group(); g.add_argument("--teste", action="store_true", help="envia só o vg00.dat"); g.add_argument("--dia", type=int)
    ap.add_argument("--sem-conferir", action="store_true", help="não lê de volta depois de gravar")
    a = ap.parse_args(argv)
    try:
        arquivos = escolher(a.pasta, a.teste, a.dia)
        for c, d in arquivos: print("ok  %s  %d bytes" % (c, len(d)))
        if a.checar: print("%d arquivo(s) conferidos; nada foi enviado." % len(arquivos)); return 0
        addr = os.environ.get("F3_ADDR", "")
        if not re.fullmatch(r"([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}", addr): raise Erro("defina F3_ADDR com o endereço da pulseira (veja o começo deste arquivo)")
        T.use("src", "device"); import f3_link as L, f3_flash as F                                # do toolkit
        j = F.Journal(F.default_log("viagem_enviar"), print)
        try:
            j.trace("arquivos: %s" % ", ".join("%s %d" % (c, len(d)) for c, d in arquivos))
            enviar(lambda: L.open_link(addr), arquivos, lambda link, d, c: F.write_file(link, d, c, trace=j.trace), L.read_raw, F.pause, j, not a.sem_conferir)
        except L.Error as e: raise Erro(str(e))
        finally: j.close()
        return 0
    except Erro as e: print("ERRO: %s" % e, file=sys.stderr); return 1
    except KeyboardInterrupt: print("\ninterrompido. Um arquivo pela metade fica com erro no app (ele avisa); rode de novo.", file=sys.stderr); return 130


if __name__ == "__main__": sys.exit(main())
