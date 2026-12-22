# SPDX-License-Identifier: Apache-2.0
"""Compila todos os apps e roda todos os testes de emulador (tests/test_*.py). Sai com erro se algum falhar.

    python -I tools/test.py"""
import glob, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import toolkit as T
import build

if build.main([]): sys.exit("o build falhou")
falhas = []
for t in sorted(glob.glob(os.path.join(T.REPO, "tests", "test_*.py"))):
    t0 = time.time(); p = subprocess.run([sys.executable, "-I", t], capture_output=True, text=True, encoding="utf-8", errors="replace")
    linhas = [l for l in p.stdout.splitlines() if l.startswith("PASS")]; ruins = [l for l in p.stdout.splitlines() if l.startswith("FAIL")]
    ok = p.returncode == 0 and not ruins
    print("%s %s: %d verificações, %.0f s" % ("OK  " if ok else "FALHOU", os.path.basename(t), len(linhas) + len(ruins), time.time() - t0))
    if not ok: falhas.append(t); print("\n".join(ruins) + ("\n" + p.stderr[-2000:] if p.returncode else ""))
sys.exit(1 if falhas else 0)
