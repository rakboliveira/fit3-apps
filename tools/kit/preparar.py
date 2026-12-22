# SPDX-License-Identifier: Apache-2.0
"""Prepara o PC para o primeiro flash da Galaxy Fit3: confere o ambiente, baixa e confere o firmware, compila tudo e roda os testes.

    python tools/kit/preparar.py                    # tudo, perguntando antes de baixar ou instalar algo
    python tools/kit/preparar.py --sem-download     # nunca baixa nada (usa o que já existe)
    python tools/kit/preparar.py --so-conferir      # só confere o ambiente e o firmware; não compila nem testa
    python tools/kit/preparar.py --firmware C:\\caminho\\stock-aza3.bin   # usa a sua cópia do firmware (confere o SHA-256)

Opções: --sim (responde "sim" às perguntas de download e de pip), --refazer (gera de novo os pacotes e imagens), --sem-testes.

O script NUNCA fala com o relógio: não roda f3_flash.py, f3x_install.py, f3_pull.py nem explorador_baixar.py, e não usa Bluetooth.
No fim, só IMPRIME os comandos para você rodar à mão. Só biblioteca padrão do Python (3.9+).
Nada do que ele gera (firmware, .bin, .f3x) vai para o git: fica em fit3-toolkit/local/ e em fit3-apps/build/, ambos ignorados."""
import argparse, hashlib, importlib.metadata as im, os, shutil, subprocess, sys, time, urllib.request
for _s in (sys.stdout, sys.stderr): _s.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

sys.dont_write_bytecode = True
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOLKIT = os.path.abspath(os.environ.get("FIT3_TOOLKIT") or os.path.join(REPO, "..", "fit3-toolkit"))
TOOLKIT_URL = "https://github.com/yksen/fit3-toolkit"
TOOLKIT_COMMIT = "ef2adb5f794486fa7167734f23caf98804b2fcb7"
FW_SHA256 = "25e692badec82afe111c517c19c5dbdb1d28c8558c2b027143c43f5c8d05998a"
FW_TAMANHO = 18265369
FW_URL = "https://raw.githubusercontent.com/yuriyurin/fit3-flasher/main/firmware/stock-aza3.bin"
MODULOS = [("numpy", "numpy", None), ("PIL", "pillow", None), ("unicorn", "unicorn", "2.1.4"), ("capstone", "capstone", None)]  # capstone testado com 5.0.7 e 5.0.9
# Estes scripts falam com o relógio. Este script nunca os executa: `rodar` recusa qualquer comando que cite um deles.
PROIBIDOS = ("f3_flash", "f3x_install", "f3_pull", "f3_stock", "explorador_baixar", "f3_link", "mock_watch")

args = None
avisos = []; faltas = []


def ok(m): print("  [OK]    " + m)
def info(m): print("          " + m)
def aviso(m): print("  [AVISO] " + m); avisos.append(m)
def falta(m): print("  [FALTA] " + m); faltas.append(m)
def titulo(m): print("\n== %s ==" % m)


def pergunta(texto):
    """pede confirmação; sem terminal interativo só aceita com --sim"""
    if args.sim: print("  ? %s -> sim (--sim)" % texto); return True
    if not sys.stdin.isatty(): print("  ? %s -> não (sem terminal; use --sim para aceitar)" % texto); return False
    return input("  ? %s [s/N] " % texto).strip().lower() in ("s", "sim", "y", "yes")


def rodar(cmd, cwd=None, saida=False):
    """roda um comando local (compilar, testar, git, pip). Recusa qualquer coisa que toque no relógio."""
    txt = " ".join(map(str, cmd))
    if any(p in txt for p in PROIBIDOS): sys.exit("BUG: este script não pode rodar comandos de Bluetooth: " + txt)
    return subprocess.run(cmd, cwd=cwd, capture_output=saida, text=True, encoding="utf-8", errors="replace")


def sha256(caminho):
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def py(*partes, cwd=TOOLKIT):
    return rodar([sys.executable, "-I", *partes], cwd=cwd)


# ---------------------------------------------------------------- 1. ambiente
def versao_modulo(pacote):
    try: return im.version(pacote)
    except im.PackageNotFoundError: return None


def conferir_ferramentas():
    titulo("1. Ferramentas")
    v = sys.version_info
    if v < (3, 9): falta("Python %d.%d é velho demais: instale o Python 3.12 (python.org ou: winget install Python.Python.3.12)" % v[:2])
    else: ok("Python %d.%d.%d (testado: 3.12.4; o toolkit relata 3.11)" % v[:3])
    try:
        import socket
        if hasattr(socket, "AF_BLUETOOTH") and hasattr(socket, "BTPROTO_RFCOMM"): ok("Python com suporte a Bluetooth RFCOMM (necessário no dia do flash)")
        else: aviso("este Python não tem socket.AF_BLUETOOTH/BTPROTO_RFCOMM: sem isso o flash não funciona. Use o Python do python.org para Windows.")
    except Exception as e: aviso("não consegui checar o Bluetooth do Python: %s" % e)
    if sys.platform != "win32": aviso("sistema %s: o guia foi escrito para Windows" % sys.platform)

    ruins = []
    for mod, pacote, esperada in MODULOS:
        ver = versao_modulo(pacote)
        if ver is None: ruins.append(pacote + ("==" + esperada if esperada else "")); falta("módulo %s não instalado" % pacote)
        elif esperada and ver != esperada: aviso("%s %s (testado: %s)" % (pacote, ver, esperada)); ok("módulo %s %s" % (pacote, ver))
        else: ok("módulo %s %s" % (pacote, ver))
    if ruins:
        cmd = [sys.executable, "-m", "pip", "install", *ruins]
        info("para instalar: " + " ".join(cmd))
        if pergunta("Instalar com pip agora (baixa pacotes da internet)?") and not args.sem_download:
            if rodar(cmd).returncode == 0:
                for r in ruins: faltas[:] = [f for f in faltas if r.split("==")[0] not in f]
                ok("módulos instalados")
            else: aviso("o pip falhou; instale à mão com o comando acima")
        elif args.sem_download: info("(--sem-download: não instalei)")

    gcc = shutil.which("arm-none-eabi-gcc")
    if not gcc: falta("arm-none-eabi-gcc não está no PATH: instale o Arm GNU Toolchain 15.2.rel1 (arm-gnu-toolchain-15.2.rel1-mingw-w64-x86_64-arm-none-eabi.zip, developer.arm.com), descompacte em C:\\fit3\\tools e ponha a pasta bin no PATH do usuário. Abra um terminal novo depois.")
    else:
        saida = rodar([gcc, "--version"], saida=True).stdout.splitlines()[0]
        ok("gcc: " + saida + ("" if "15.2" in saida else "  (testado: 15.2.rel1; com outra versão o .f3x muda de bytes, só o código)"))
    if not shutil.which("git"): falta("git não está no PATH (winget install Git.Git)")
    else: ok("git: " + rodar(["git", "--version"], saida=True).stdout.strip())


def conferir_toolkit():
    titulo("2. fit3-toolkit no commit fixado")
    f3x = os.path.join(TOOLKIT, "src", "f3x", "f3x.py")
    if not os.path.isfile(f3x):
        falta("fit3-toolkit não encontrado em %s" % TOOLKIT)
        if shutil.which("git") and not args.sem_download and pergunta("Clonar %s nessa pasta e fixar o commit %s?" % (TOOLKIT_URL, TOOLKIT_COMMIT[:7])):
            if os.path.exists(TOOLKIT) and os.listdir(TOOLKIT): aviso("a pasta existe e não está vazia: não clonei"); return
            if rodar(["git", "clone", TOOLKIT_URL, TOOLKIT]).returncode or rodar(["git", "checkout", "--quiet", TOOLKIT_COMMIT], cwd=TOOLKIT).returncode:
                aviso("o clone falhou"); return
            faltas[:] = [f for f in faltas if "fit3-toolkit não" not in f]
        else:
            info("para clonar: git clone %s \"%s\" ; git -C \"%s\" checkout %s" % (TOOLKIT_URL, TOOLKIT, TOOLKIT, TOOLKIT_COMMIT))
            return
    if not shutil.which("git"): return
    r = rodar(["git", "rev-parse", "HEAD"], cwd=TOOLKIT, saida=True)
    head = r.stdout.strip()
    if r.returncode: aviso("%s não é um clone git: não sei o commit" % TOOLKIT)
    elif head == TOOLKIT_COMMIT: ok("toolkit em %s (commit testado)" % TOOLKIT)
    else: aviso("toolkit no commit %s, não no testado %s. Para fixar: git -C \"%s\" checkout %s" % (head[:7], TOOLKIT_COMMIT[:7], TOOLKIT, TOOLKIT_COMMIT))
    sujo = rodar(["git", "status", "--porcelain", "--untracked-files=no"], cwd=TOOLKIT, saida=True).stdout.strip()
    if sujo: aviso("o toolkit tem arquivos versionados alterados:\n" + sujo)


def conferir_firmware():
    titulo("3. Firmware original (stock-aza3.bin)")
    pasta = os.path.join(TOOLKIT, "local", "firmware"); destino = os.path.join(pasta, "stock-aza3.bin")
    if not os.path.isdir(TOOLKIT): falta("sem toolkit não há onde guardar o firmware"); return None
    if args.firmware:
        if not os.path.isfile(args.firmware): falta("--firmware: arquivo não existe: %s" % args.firmware); return None
        if sha256(args.firmware) != FW_SHA256: falta("--firmware: SHA-256 diferente do esperado. NÃO use este arquivo."); return None
        os.makedirs(pasta, exist_ok=True)
        if not os.path.isfile(destino): shutil.copyfile(args.firmware, destino)
    if not os.path.isfile(destino):
        falta("firmware não encontrado em %s" % destino)
        if args.sem_download: info("(--sem-download) copie o seu stock-aza3.bin para essa pasta ou use --firmware"); return None
        print("  Fonte de terceiros: %s (%d bytes, sem licença; a segurança é só o SHA-256 abaixo)." % (FW_URL, FW_TAMANHO))
        if not pergunta("Baixar o firmware (~17,4 MB) agora?"): return None
        os.makedirs(pasta, exist_ok=True); parcial = destino + ".part"
        try: urllib.request.urlretrieve(FW_URL, parcial)
        except Exception as e: aviso("download falhou: %s" % e); return None
        if sha256(parcial) != FW_SHA256:
            os.replace(parcial, destino + ".rejeitado"); falta("SHA-256 do arquivo baixado NÃO confere; guardei como stock-aza3.bin.rejeitado. Não use."); return None
        os.replace(parcial, destino); faltas[:] = [f for f in faltas if "firmware não encontrado" not in f]
    h = sha256(destino)
    if h == FW_SHA256: ok("SHA-256 confere (%s…%s), %d bytes" % (h[:8], h[-6:], os.path.getsize(destino)))
    else: falta("SHA-256 DIFERENTE (%s). Pare: não use este arquivo." % h); return None
    return destino


# ---------------------------------------------------------------- 2. build e testes
def gerar_pacotes(stock):
    titulo("4. Pacote do hub e imagens de teste (a partir do firmware, local/ do toolkit)")
    fw = os.path.join(TOOLKIT, "local", "firmware"); re_ = os.path.join(TOOLKIT, "local", "re"); os.makedirs(re_, exist_ok=True)
    passos = [  # (saida, comando, descrição)
        (os.path.join(fw, "hub.bin"), ["src/build_firmware.py", stock, os.path.join(fw, "hub.bin")], "pacote do hub (é ESTE que vai para a pulseira)"),
        (os.path.join(fw, "hubtest.bin"), ["src/build_firmware.py", stock, os.path.join(fw, "hubtest.bin"), "--hub", "counter", "--no-native-transitions"], "pacote só para o emulador (hubtest)"),
        (os.path.join(re_, "main-hubtest.bin"), ["src/firmware/fwx.py", os.path.join(fw, "hubtest.bin"), "main", os.path.join(re_, "main-hubtest.bin")], "imagem principal do hubtest"),
        (os.path.join(fw, "fit3-hubhost.bin"), ["src/build_firmware.py", stock, os.path.join(fw, "fit3-hubhost.bin"), "--hub", "counter,dice"], "pacote só para o emulador (hubhost)"),
        (os.path.join(re_, "main-hubhost.bin"), ["src/firmware/fwx.py", os.path.join(fw, "fit3-hubhost.bin"), "main", os.path.join(re_, "main-hubhost.bin")], "imagem principal do hubhost"),
    ]
    for saida, cmd, desc in passos:
        nome = os.path.relpath(saida, TOOLKIT)
        if os.path.isfile(saida) and not args.refazer and os.path.getmtime(saida) >= os.path.getmtime(stock):
            ok("já existe: %s (use --refazer para gerar de novo)" % nome); continue
        t0 = time.time(); print("  ... %s: %s" % (desc, nome)); r = py(*cmd)
        if r.returncode or not os.path.isfile(saida): falta("falhou: %s" % desc); return False
        ok("%s (%.0f s)" % (nome, time.time() - t0))
    hub = os.path.join(fw, "hub.bin")
    info("hub.bin: %d bytes, SHA-256 %s" % (os.path.getsize(hub), sha256(hub)))
    return True


def compilar_apps():
    titulo("5. Apps (.f3x)")
    if py("tools/build.py", cwd=REPO).returncode: falta("o build dos apps falhou"); return []
    pasta = os.path.join(REPO, "build"); lista = sorted(f for f in os.listdir(pasta) if f.endswith(".f3x")) if os.path.isdir(pasta) else []
    for f in lista: info("%s  %d bytes  sha256 %s…" % (f, os.path.getsize(os.path.join(pasta, f)), sha256(os.path.join(pasta, f))[:12]))
    return lista


def testar():
    titulo("6. Testes de emulador (sem relógio)")
    t0 = time.time()
    if py("tools/test.py", cwd=REPO).returncode: falta("algum teste falhou: NÃO siga para o flash"); return False
    ok("todos os testes passaram (%.0f s)" % (time.time() - t0)); return True


# ---------------------------------------------------------------- 3. comandos finais
def imprimir_comandos(apps):
    titulo("Pronto para o dia do flash. Comandos para rodar À MÃO (este script não executou nenhum)")
    fw = os.path.join(TOOLKIT, "local", "firmware", "hub.bin")
    print("Antes: siga o checklist pré-flash do guia (docs/kit-flash/README.md, etapa F): versão R390XXU0AZA3, bateria, reset de fábrica, pareamento.\n")
    print("```powershell")
    print('cd "%s"' % TOOLKIT)
    print('$env:F3_ADDR = "AA:BB:CC:DD:EE:FF"   # troque pelo endereço da SUA pulseira; não grave em arquivo')
    print('python -I src/device/f3_flash.py "%s"                                  # 1. plano (não toca na pulseira)' % fw)
    print('python -I src/device/f3_flash.py "%s" --upload --verify                # 2. ensaio: envia e confere (~20 min); precisa dizer "idêntico"' % fw)
    print('python -I src/device/f3_flash.py "%s" --upload --verify --start-update # 3. INSTALA, sem volta; digite FLASH' % fw)
    print("# depois: abra o hub na pulseira uma vez, desligue o Bluetooth do celular, pareie com o PC de novo")
    print("python -I src/device/f3x_install.py list")
    for a in apps: print('python -I src/device/f3x_install.py install "%s"' % os.path.join(REPO, "build", a))
    print('python -I "%s"        # depois de gravar com o Explorador (precisa de $env:F3_ADDR)' % os.path.join(REPO, "tools", "explorador_baixar.py"))
    print("```")


def main():
    global args
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sem-download", action="store_true", help="nunca baixa nem clona nem instala nada")
    ap.add_argument("--so-conferir", action="store_true", help="só confere ambiente e firmware")
    ap.add_argument("--sem-testes", action="store_true", help="compila mas não roda os testes")
    ap.add_argument("--refazer", action="store_true", help="gera de novo pacotes e imagens que já existem")
    ap.add_argument("--sim", action="store_true", help="responde sim às perguntas de download/pip")
    ap.add_argument("--firmware", help="caminho do seu stock-aza3.bin (conferido pelo SHA-256)")
    args = ap.parse_args()
    print("fit3-apps: preparação do PC para o flash (%s)\nRepositório: %s\nToolkit:     %s" % (time.strftime("%Y-%m-%d %H:%M"), REPO, TOOLKIT))
    print("Este script não usa Bluetooth e não toca na pulseira.")

    conferir_ferramentas(); conferir_toolkit(); stock = conferir_firmware()
    apps = []; testes = None
    if not args.so_conferir and not faltas and stock:
        if gerar_pacotes(stock):
            apps = compilar_apps()
            if not faltas: testes = True if args.sem_testes else testar()
    elif not args.so_conferir: titulo("Build e testes pulados"); info("resolva os itens [FALTA] acima e rode de novo.")

    titulo("Resumo")
    for f in faltas: print("  [FALTA] " + f.split("\n")[0][:150])
    for a in avisos: print("  [AVISO] " + a.split("\n")[0][:150])
    if faltas: print("\nNÃO está pronto. Resolva os itens [FALTA] e rode de novo."); return 1
    if args.so_conferir: print("\nAmbiente e firmware conferidos. Rode sem --so-conferir para compilar e testar."); return 0
    if not testes: print("\nTestes não rodaram: não siga para o flash." if args.sem_testes else "\nNão está pronto."); return 0 if args.sem_testes else 1
    print("\nTudo pronto: pacote do hub gerado, %d app(s) compilados, testes passaram." % len(apps))
    imprimir_comandos(apps); return 0


if __name__ == "__main__": sys.exit(main())
