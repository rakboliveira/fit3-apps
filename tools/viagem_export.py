# SPDX-License-Identifier: Apache-2.0
"""Gera os arquivos do app Viagem (/user/vg00.dat e /user/vgNN.dat) a partir de um JSON do caderno da viagem. Formato: docs/viagem.md.

    python -I tools/viagem_export.py local/viagem/caderno.json                    # -> local/viagem/user/ e local/viagem/relatorio.txt
    python -I tools/viagem_export.py tests/fixtures/viagem_exemplo.json --saida build/viagem_exemplo

Entrada: {"zones": [...], "days": [...], "places": [...]}. "zones": de 1 a 4 fusos {"code", "off" (minutos em relação ao UTC), "name"}; o primeiro é o de casa
(a pulseira antes e depois da viagem), e o código de cada fuso é o código de país ("country") dos lugares que ficam nele. Os dias como get_days do caderno os devolve (date, city, title, items com kind, title, place, placeId, startTime,
endTime, mode, durationMin, note) e os lugares como search_places (id, country, lat, lng, approximate). Só "stop" e "leg" viram itens; seções, notas, links e
listas ficam de fora. Coordenadas vêm SÓ do lugar ligado ao item (placeId): nada é inventado nem estimado.

Os dados reais da viagem nunca vão para o git: com a saída dentro deste repositório, ela precisa estar numa pasta ignorada (local/, build/), ou nada é gravado.
O mapa já sai projetado em pixels (o relógio não tem ponto flutuante): equiretangular com o cosseno da latitude média, norte para cima, a mesma escala nos dois eixos."""
import argparse, json, math, os, re, subprocess, sys, unicodedata
for _s in (sys.stdout, sys.stderr): _s.reconfigure(encoding="utf-8", errors="replace")

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE_MAX = 4096                                                  # o app lê no máximo 4 KB por arquivo
MAX_ITEMS, MAX_POINTS, MAX_DAYS = 40, 24, 40
MAP_W = MAP_H = 232                                              # área do mapa no app (px)
MARGIN = 18                                                      # metade de um círculo numerado e uma folga
SCALE_MAX_PX = 96
NICE_M = [50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000, 100000, 200000, 500000, 1000000, 2000000, 5000000]
MAX_ZONES = 4
MODES = {"car": "carro", "flight": "voo", "plane": "voo", "walk": "a pe", "walking": "a pe", "train": "trem", "bus": "onibus", "boat": "barco", "taxi": "taxi",
         "metro": "metro", "van": "van"}
NOTE_LIMITS = [400, 240, 160, 80, 0]
TITLE_MAX, PLACE_MAX, CITY_MAX, DAYTITLE_MAX = 48, 40, 32, 40


class Erro(Exception): pass


def texto(s, limite=None):
    """uma linha só, só com os caracteres que as fontes da pulseira têm (ASCII 0x20..0x7a, fit3-toolkit docs/assets.md: sem acentos, sem { | } ~);
    corta em `limite` caracteres com '...'. Um glifo que falte pode travar o desenho (no emulador, trava)."""
    s = str(s or "")
    for a, b in (("→", ">"), ("←", "<"), ("–", "-"), ("—", "-"), ("“", '"'), ("”", '"'), ("‘", "'"), ("’", "'"), ("…", "..."), ("º", "o"), ("ª", "a"), ("·", "-"),
                 ("°", " graus"), ("{", "("), ("}", ")"), ("|", "/")):
        s = s.replace(a, b)
    s = re.sub(r"~\s*(?=\d)", "aprox. ", s).replace("~", "")
    s = unicodedata.normalize("NFKD", s); s = "".join(c for c in s if not unicodedata.combining(c))
    s = "".join(c if 0x20 <= ord(c) <= 0x7a else " " for c in s)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\(\s*\)", "", s).strip()                        # um nome em árabe que sumiu deixa "( )"
    s = re.sub(r"\s+", " ", s).strip()
    if limite is not None and len(s) > limite: s = (s[:max(0, limite - 3)].rstrip() + "...") if limite >= 4 else ""
    return s


def hhmm(t):
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", t or "")
    if not m: return ""
    h, mi = int(m.group(1)), int(m.group(2))
    return "%02d%02d" % (h, mi) if h < 24 and mi < 60 else ""


def nice_scale(px_per_m):
    best = None
    for m in NICE_M:
        if m * px_per_m <= SCALE_MAX_PX: best = m
    if best is None: best = NICE_M[0]
    px = max(4, int(round(best * px_per_m)))
    return px, ("%d m" % best if best < 1000 else "%d km" % (best // 1000))


def project(coords):
    """[(lat, lng)] -> ([(x, y)], escala_px, rótulo). Uma só posição (ou todas muito perto) fica no centro, com a escala de uma área de 400 m."""
    lat_m = sum(c[0] for c in coords) / len(coords); k = math.cos(math.radians(lat_m))
    xs = [c[1] * 111320.0 * k for c in coords]; ys = [-c[0] * 110574.0 for c in coords]   # metros, y para baixo (norte em cima)
    span = max(max(xs) - min(xs), max(ys) - min(ys), 400.0)
    ppm = (MAP_W - 2 * MARGIN) / span
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    pts = [(int(round(MAP_W / 2 + (x - cx) * ppm)), int(round(MAP_H / 2 + (y - cy) * ppm))) for x, y in zip(xs, ys)]
    pts = [(min(MAP_W - 1, max(0, x)), min(MAP_H - 1, max(0, y))) for x, y in pts]
    px, lab = nice_scale(ppm)
    return pts, px, lab


def day_zone(day, places, codes, prev):
    """o fuso em que a pulseira deve estar: o do país do último lugar do dia que tem fuso; senão o do dia anterior"""
    z = None
    for it in day.get("items", []):
        p = places.get(it.get("placeId") or "")
        if p and p.get("country") in codes: z = p["country"]
    return z or prev


def read_zones(doc):
    zs = doc.get("zones")
    if not isinstance(zs, list) or not 1 <= len(zs) <= MAX_ZONES: raise Erro("o JSON precisa de 'zones' com 1 a %d fusos (docs/viagem.md)" % MAX_ZONES)
    out = []
    for z in zs:
        code, off, name = str(z.get("code", "")), z.get("off"), texto(z.get("name"), 16)
        if not re.fullmatch(r"[A-Za-z0-9]{1,4}", code) or not isinstance(off, int) or not -720 <= off <= 840 or not name: raise Erro("fuso inválido: %r" % z)
        if code in [c for c, _, _ in out]: raise Erro("fuso repetido: %s" % code)
        out.append((code, off, name))
    return out


def build_day(n, day, places, rep):
    date = day.get("date", "")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date): raise Erro("dia sem data válida: %r" % date)
    items = [it for it in day.get("items", []) if it.get("kind") in ("stop", "leg")]
    if len(items) > MAX_ITEMS: rep.append("  %s: %d itens, só os %d primeiros entram" % (date, len(items), MAX_ITEMS)); items = items[:MAX_ITEMS]
    pts, uniq, idx, coords = [], [], [], []                       # idx[i] = índice do ponto do item i, ou -1
    seq = 0; sem_coord, sem_lugar, aprox = [], [], []
    for it in items:
        p = places.get(it.get("placeId") or "")
        title = texto(it.get("title") or it.get("place") or "(sem titulo)")
        if not it.get("placeId"): sem_lugar.append(title); idx.append(-1); continue
        if not p or not isinstance(p.get("lat"), (int, float)) or not isinstance(p.get("lng"), (int, float)):
            sem_coord.append("%s (%s)" % (title, texto(it.get("place")) or it["placeId"])); idx.append(-1); continue
        if p.get("approximate"): aprox.append(title)
        seq += 1; key = (p["lat"], p["lng"])
        if key in coords: idx.append(coords.index(key)); continue
        if len(coords) >= MAX_POINTS: rep.append("  %s: mais de %d pontos; '%s' fica fora do mapa" % (date, MAX_POINTS, title)); idx.append(-1); continue
        coords.append(key); uniq.append(seq); idx.append(len(coords) - 1)
    head = "VG1|%02d|%s|%s|%s" % (n, date.replace("-", ""), texto(day.get("city"), CITY_MAX), texto(day.get("title"), DAYTITLE_MAX))
    lines_map = []
    if coords:
        xy, spx, slab = project(coords)
        lines_map.append("E|%d|%s" % (spx, slab))
        lines_map += ["P|%d|%d|%d" % (x, y, uniq[i]) for i, (x, y) in enumerate(xy)]
    for lim in NOTE_LIMITS:
        body, cortes = [], 0
        for it, pi in zip(items, idx):
            note = it.get("note") or ""
            if it.get("kind") == "leg":
                pre = [MODES.get(it.get("mode"), texto(it.get("mode")))] if it.get("mode") else []
                if isinstance(it.get("durationMin"), (int, float)) and it["durationMin"] > 0: pre.append("%d min" % it["durationMin"])
                if pre: note = ", ".join(x for x in pre if x) + (". " + note if note else "")
            nt = texto(note)
            if len(nt) > lim: cortes += 1
            p = places.get(it.get("placeId") or "") or {}
            body.append("I|%s|%s|%s|%s|%s|%d|%d|%s" % (hhmm(it.get("startTime")), hhmm(it.get("endTime")), "L" if it.get("kind") == "leg" else "S",
                        texto(it.get("title") or it.get("place"), TITLE_MAX) or "(sem titulo)", texto(it.get("place"), PLACE_MAX), pi, 1 if p.get("approximate") else 0,
                        texto(nt, lim) if lim else ""))
        data = ("\n".join([head] + lines_map + body) + "\n").encode("utf-8")
        if len(data) <= FILE_MAX: break
    else:
        raise Erro("%s não cabe em %d bytes nem sem as notas" % (date, FILE_MAX))
    if cortes: rep.append("  %s: %d nota(s) cortada(s) em %d caracteres" % (date, cortes, lim))
    return data, dict(date=date, items=len(items), points=len(coords), sem_coord=sem_coord, sem_lugar=sem_lugar, aprox=aprox, size=len(data))


def ignored_or_outside(path):
    """True se `path` está fora deste repositório ou numa pasta que o git ignora"""
    ap = os.path.abspath(path)
    if os.path.commonpath([ap, REPO]) != REPO: return True
    probe = os.path.join(os.path.relpath(ap, REPO), "vg00.dat")
    r = subprocess.run(["git", "-C", REPO, "check-ignore", "-q", probe], capture_output=True)
    return r.returncode == 0


def export(src, out, hora=True):
    doc = json.load(open(src, encoding="utf-8"))
    days = doc.get("days") if isinstance(doc, dict) else None
    if not isinstance(days, list) or not days: raise Erro("o JSON precisa de uma lista 'days'")
    days = [d for d in days if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(d.get("date", "")))]
    days.sort(key=lambda d: d["date"])
    if len(days) > MAX_DAYS: raise Erro("mais de %d dias" % MAX_DAYS)
    places = {p["id"]: p for p in doc.get("places", []) if isinstance(p, dict) and p.get("id")}
    zones = read_zones(doc); codes = [c for c, _, _ in zones]
    if not ignored_or_outside(out): raise Erro("%s está dentro do repositório e não é ignorada pelo git: use local/ ou build/" % out)
    os.makedirs(out, exist_ok=True)
    rep, info, idx_lines, prev = [], [], ["VG1", "H|%d" % (1 if hora else 0)] + ["Z|%s|%d|%s" % z for z in zones], codes[0]
    files = {}
    for n, d in enumerate(days, 1):
        data, inf = build_day(n, d, places, rep)
        prev = day_zone(d, places, codes, prev); inf["zone"] = prev; info.append(inf)
        files["vg%02d.dat" % n] = data
        idx_lines.append("D|%02d|%s|%s|%s|%s" % (n, d["date"].replace("-", ""), prev, texto(d.get("city"), CITY_MAX), texto(d.get("title"), DAYTITLE_MAX)))
    files["vg00.dat"] = ("\n".join(idx_lines) + "\n").encode("utf-8")
    if len(files["vg00.dat"]) > FILE_MAX: raise Erro("o índice passou de %d bytes" % FILE_MAX)
    for old in os.listdir(out):
        if re.fullmatch(r"vg\d\d\.dat", old) and old not in files: os.remove(os.path.join(out, old))
    for name, data in files.items():
        with open(os.path.join(out, name), "wb") as f: f.write(data)
    return files, info, rep


def report(info, rep, files):
    L = ["Arquivos: %d (maior: %d bytes; limite %d)" % (len(files), max(len(v) for v in files.values()), FILE_MAX), ""]
    for i in info:
        L.append("%s (%s): %d itens, %d pontos no mapa, %d bytes" % (i["date"], i["zone"], i["items"], i["points"], i["size"]))
    L += ["", "Itens com lugar, mas o lugar não tem coordenada no caderno:"]
    L += ["  %s: %s" % (i["date"], x) for i in info for x in i["sem_coord"]] or ["  nenhum"]
    L += ["", "Itens com coordenada marcada como aproximada no caderno:"]
    L += ["  %s: %s" % (i["date"], x) for i in info for x in i["aprox"]] or ["  nenhum"]
    L += ["", "Itens sem lugar ligado (ficam fora do mapa):"]
    L += ["  %s: %s" % (i["date"], ", ".join(i["sem_lugar"])) for i in info if i["sem_lugar"]] or ["  nenhum"]
    L += ["", "Cortes:"] + (rep or ["  nenhum"])
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("json"); ap.add_argument("--saida", default=os.path.join(REPO, "local", "viagem", "user"))
    ap.add_argument("--sem-hora", action="store_true", help="grava H|0 no índice: o app não lê a hora do relógio")
    ap.add_argument("--relatorio", help="onde gravar o relatório (padrão: ao lado da saída)")
    a = ap.parse_args(argv)
    try: files, info, rep = export(a.json, a.saida, not a.sem_hora)
    except (Erro, OSError, ValueError) as e: print("ERRO: %s" % e, file=sys.stderr); return 1
    txt = report(info, rep, files); dst = a.relatorio or os.path.join(os.path.dirname(os.path.abspath(a.saida)), "relatorio.txt")
    if not ignored_or_outside(os.path.dirname(dst)): print("ERRO: o relatório tem dados da viagem; grave fora do git", file=sys.stderr); return 1
    with open(dst, "w", encoding="utf-8") as f: f.write(txt)
    print("%d arquivos em %s; relatório em %s" % (len(files), a.saida, dst))
    return 0


if __name__ == "__main__": sys.exit(main())
