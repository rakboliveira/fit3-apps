# SPDX-License-Identifier: Apache-2.0
"""Onde estão o fit3-toolkit e as pastas deste repositório. Usado pelo build e pelos testes.

O toolkit é procurado na variável de ambiente FIT3_TOOLKIT ou, se ela não existir, na pasta ao lado deste repositório (../fit3-toolkit).
Nada aqui altera o toolkit: ele só é lido."""
import os, sys
for _s in (sys.stdout, sys.stderr): _s.reconfigure(encoding="utf-8", errors="replace")

sys.dont_write_bytecode = True                                   # não deixar __pycache__ dentro do toolkit
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLKIT = os.path.abspath(os.environ.get("FIT3_TOOLKIT") or os.path.join(REPO, "..", "fit3-toolkit"))
BUILD = os.path.join(REPO, "build")
LIB = os.path.join(REPO, "lib")
APPS = os.path.join(REPO, "apps")


def check():
    if not os.path.isfile(os.path.join(TOOLKIT, "src", "f3x", "f3x.py")):
        sys.exit("Não achei o fit3-toolkit em %s. Defina FIT3_TOOLKIT com o caminho dele." % TOOLKIT)
    return TOOLKIT


def use(*parts):
    """põe pastas do toolkit no começo do sys.path (ex.: use("src", "emu"))"""
    check(); p = os.path.join(TOOLKIT, *parts)
    if p not in sys.path: sys.path.insert(0, p)
    return p


def f3x_path(app):
    return os.path.join(BUILD, app + ".f3x")


def image(name):
    """uma imagem do firmware gerada pelo toolkit (local/re/...), que nunca vem para este repositório"""
    p = os.path.join(TOOLKIT, "local", "re", name)
    if not os.path.isfile(p): sys.exit("Falta %s. Gere com o toolkit (docs/testes.md)." % p)
    return p
