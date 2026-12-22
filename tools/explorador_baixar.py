# SPDX-License-Identifier: Apache-2.0
"""Baixa as gravações do Explorador da Galaxy Fit3 para o PC. Só lê: não grava nem apaga nada no relógio.

Rode no PC pareado com o relógio, com o Bluetooth do celular desligado, e com o endereço da pulseira na variável F3_ADDR
(nunca escrito em arquivo do repositório):
    PowerShell:  $env:F3_ADDR = "AA:BB:CC:DD:EE:FF"; python tools/explorador_baixar.py
O toolkit é achado como no build (FIT3_TOOLKIT ou ../fit3-toolkit).
Os arquivos vão para a pasta "gravacoes-<data>-<hora>", sem sobrescrever downloads anteriores.
Precisa do firmware do toolkit com os ajustes de Bluetooth ativos e do PC pareado com o relógio."""
import os, re, struct, sys, time
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, AQUI)
import toolkit as T
SENSORES = (0, 1, 3, 6, 7, 8, 9, 10, 11, 12, 99)


def baixar(conectar, F, saida, dizer=print, pausa=3):
    ok = []; falhas = []
    for s in SENSORES:
        nome = "exp%02d.bin" % s
        try:
            link = conectar()
            try: dados = F.read_raw(link, "/user/" + nome, 8192)
            finally: link.close()
        except F.Error as e: dizer("%s: não li (%s)" % (nome, e)); falhas.append(nome); time.sleep(pausa); continue
        if not dados: dizer("%s: ainda não gravado" % nome)
        elif len(dados) < 32 or struct.unpack_from("<I", dados)[0] != 0x31505845: dizer("%s: conteúdo inesperado, ignorado" % nome); falhas.append(nome)
        else:
            os.makedirs(saida, exist_ok=True)
            with open(os.path.join(saida, nome), "wb") as f: f.write(dados)
            dizer("%s: OK, %d bytes" % (nome, len(dados))); ok.append(nome)
        time.sleep(pausa)
    dizer("%d gravação(ões) em %s" % (len(ok), saida) if ok else "Nenhuma gravação baixada.")
    return ok, falhas


def main():
    addr = os.environ.get("F3_ADDR", "")
    if len(sys.argv) != 1 or not re.fullmatch(r"([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}", addr): sys.exit(__doc__)
    T.use("src", "device")
    try: import f3_link as F
    except ImportError: sys.exit("Não achei src/device/f3_link.py no fit3-toolkit (%s)." % T.TOOLKIT)
    _, falhas = baixar(lambda: F.open_link(addr), F, os.path.join(T.REPO, time.strftime("gravacoes-%Y-%m-%d-%H%M%S")))
    sys.exit(1 if falhas else 0)


if __name__ == "__main__": main()
