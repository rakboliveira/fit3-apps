# SPDX-License-Identifier: Apache-2.0
"""Compila os apps de apps/<nome>/<nome>.c para build/<nome>.f3x, usando o fit3-toolkit sem alterá-lo.

    python -I tools/build.py              # todos os apps
    python -I tools/build.py nivel        # só um

Cada app é uma pasta apps/<nome>/ com <nome>.c (inclui "ui.h" do toolkit e os headers de lib/) e, se quiser, icon.png (64 x 64).
O nome mostrado no relógio vem do APP_EXPORT. Nada é enviado ao relógio."""
import argparse, os, shutil, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import toolkit as T

T.use("src", "assets"); T.use("src", "watch"); T.use("src", "f3x")
import f3x, gen, mkicon, build_f3x                                # do toolkit


def apps():
    return sorted(n for n in os.listdir(T.APPS) if os.path.isfile(os.path.join(T.APPS, n, n + ".c")))


def build(name):
    return build_source(os.path.join(T.APPS, name, name + ".c"), T.f3x_path(name), os.path.join(T.APPS, name, "icon.png"))


def build_source(src, out, icon=""):
    """compila um .c qualquer (ex.: um app de teste em tests/) para `out`"""
    label = f3x.default_name(src)
    if not label: raise f3x.Error("%s: falta APP_EXPORT com nome" % src)
    wd = tempfile.mkdtemp(prefix="f3x_")
    try:
        image, off, rel = f3x.compile_app(src, wd, [gen.generate(list(gen.APPS), False, os.path.join(wd, "gen")), T.LIB])
        ic = build_f3x.png_icon(icon) if os.path.isfile(icon) else mkicon.encode_indexed4(*mkicon.draw("hub", 64))
        data = f3x.pack(label, image, off, rel, ic)
    finally:
        shutil.rmtree(wd, ignore_errors=True)
    f3x.parse(data)                                               # o mesmo exame que o hub e o instalador fazem
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "wb") as f: f.write(data)
    print("%s: %r, %d bytes (imagem %d, %d relocações)" % (os.path.relpath(out, T.REPO), label, len(data), len(image), len(rel)))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0]); ap.add_argument("app", nargs="*"); a = ap.parse_args(argv)
    names = a.app or apps(); bad = [n for n in names if n not in apps()]
    if bad: sys.exit("app desconhecido: %s (existem: %s)" % (", ".join(bad), ", ".join(apps())))
    fail = 0
    for n in names:
        try: build(n)
        except f3x.Error as e: print("ERRO %s: %s" % (n, e), file=sys.stderr); fail = 1
    return fail


if __name__ == "__main__": sys.exit(main())
