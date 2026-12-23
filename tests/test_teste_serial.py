# SPDX-License-Identifier: Apache-2.0
"""A página web/teste-serial/index.html (Web Serial, só leitura), sem relógio e sem Bluetooth: o bloco <script id="nucleo"> da própria página roda no Node
contra uma pulseira falsa, e os bytes que ele manda e os dados que ele lê são comparados com os do read_raw do fit3-toolkit (src/device/f3_link.py) diante da
mesma pulseira falsa. Também confere a trava: nenhum comando de gravação, apagar ou atualização pode sair.
    python -I tests/test_teste_serial.py"""
import hashlib, json, os, re, shutil, socket, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import toolkit as T
T.use("src", "device"); import f3_link as L

PAGINA = os.path.join(T.REPO, "web", "teste-serial", "index.html")
CAMINHO = "/user/vg00.dat"
res = []; ok = lambda n, c, o="": (res.append(bool(c)), print("%s %s %s" % ("PASS" if c else "FAIL", n, "" if c else o)))
NODE = shutil.which("node")
if not NODE: sys.exit("precisa do Node.js no PATH para este teste")

# um vg00.dat de mentira (ASCII como o do app Viagem)
TEXTO = ("VG1\nH|1\nZ|CA|-180|Casa\nZ|LE|120|Leste\n" + "".join("D|%02d|LE|Dia de exemplo %d\n" % (i, i) for i in range(1, 40))).encode()


def bloco(b, soma=None):
    return b"\x40" + len(b).to_bytes(4, "big") + b + ((sum(b) & 0xffffffff) if soma is None else soma).to_bytes(4, "big")


def respostas(dados, tamanhos, soma_errada_em=None, cabecalho=None):
    """a resposta da pulseira a cada comando, pela ordem: 061 -> cabeçalho; cada 062 -> um bloco; o 062 final -> nada"""
    r = [cabecalho if cabecalho is not None else b"\x40" + len(dados).to_bytes(4, "big")]; off = 0
    for i, n in enumerate(tamanhos):
        b = dados[off:off + n]; off += n
        r.append(bloco(b, (sum(b) + 1) & 0xffffffff if i == soma_errada_em else None))
    return r + [b""]


CENARIOS = [
    {"nome": "um bloco, pedaços grandes", "resp": respostas(TEXTO, [len(TEXTO)]), "pedaco": 4096},
    {"nome": "três blocos, de byte em byte", "resp": respostas(TEXTO, [500, 500, len(TEXTO) - 1000]), "pedaco": 1},
    {"nome": "três blocos, pedaços de 7 (fora dos quadros)", "resp": respostas(TEXTO, [333, 333, len(TEXTO) - 666]), "pedaco": 7},
    {"nome": "arquivo vazio", "resp": respostas(b"", []), "pedaco": 64},
    {"nome": "arquivo não existe", "resp": [b"AT^FI open fail"], "pedaco": 64},
    {"nome": "soma errada no bloco 2", "resp": respostas(TEXTO, [500, 500, len(TEXTO) - 1000], soma_errada_em=1), "pedaco": 64},
    {"nome": "bloco inválido (n = 0)", "resp": [b"\x40" + len(TEXTO).to_bytes(4, "big"), b"\x40\x00\x00\x00\x00"], "pedaco": 64},
    {"nome": "maior que o limite", "resp": [b"\x40" + (100000).to_bytes(4, "big")], "pedaco": 64},
]


class PulseiraFalsa:
    """faz o papel do socket RFCOMM para o read_raw: a cada sendall, enfileira a próxima resposta do roteiro"""
    def __init__(self, resp): self.resp = list(resp); self.fila = b""; self.enviados = []
    def settimeout(self, t): pass
    def sendall(self, d):
        self.enviados.append(d); i = len(self.enviados) - 1
        if i < len(self.resp): self.fila += self.resp[i]
    def recv(self, n):
        if not self.fila: raise socket.timeout()
        c, self.fila = self.fila[:n], self.fila[n:]; return c
    def close(self): pass


def python(c):
    s = PulseiraFalsa(c["resp"])
    try: d = L.read_raw(L.Link(s), CAMINHO, limit=8192); erro = None
    except L.Error as e: d = None; erro = str(e)
    return {"enviados": [x.hex() for x in s.enviados], "dados": None if d is None else d.hex(), "erro": erro}


HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const html = fs.readFileSync(process.argv[2], "utf8");
const m = html.match(/<script id="nucleo">([\s\S]*?)<\/script>/);
const ctx = { TextEncoder, TextDecoder, setTimeout, clearTimeout, crypto: globalThis.crypto, console };
vm.createContext(ctx); vm.runInContext(m[1], ctx);
const F3 = ctx.F3;
const hex = b => Buffer.from(b).toString("hex");
const entrada = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
(async () => {
  const saida = { cenarios: [], trava: [], permitidos: [] };
  for (const c of entrada.cenarios) {
    const resp = c.resp.map(h => Buffer.from(h, "hex")), enviados = [];
    let canal;
    canal = F3.criarCanal(async b => {
      enviados.push(hex(b)); const r = resp[enviados.length - 1];
      if (r) for (let o = 0; o < r.length; o += c.pedaco) { const p = new Uint8Array(r.subarray(o, o + c.pedaco)); setTimeout(() => canal.receber(p), 0); }
    });
    const t = Date.now(); let r = null, erro = null;
    try { r = await F3.lerArquivo(canal, {}); } catch (e) { erro = e.message; }
    saida.cenarios.push({ enviados, erro, existe: r ? r.existe : null, dados: r && r.existe ? hex(r.dados) : null,
                          sha: r && r.existe ? await F3.sha256hex(r.dados) : null, ms: Date.now() - t });
  }
  for (const cmd of entrada.bloqueados) {
    const escritos = []; const canal = F3.criarCanal(async b => escritos.push(hex(b)));
    let recusado = false, msg = "";
    try { await canal.enviar(cmd.bin ? new Uint8Array(Buffer.from(cmd.bin, "hex")) : cmd.texto); } catch (e) { recusado = /bloqueado/.test(e.message); msg = e.message; }
    saida.trava.push({ cmd, recusado, escritos, msg });
  }
  for (const texto of entrada.permitidos) {
    const escritos = []; const canal = F3.criarCanal(async b => escritos.push(hex(b)));
    let erro = null; try { await canal.enviar(texto); } catch (e) { erro = e.message; }
    saida.permitidos.push({ texto, erro, escritos });
  }
  console.log(JSON.stringify(saida));
})().catch(e => { console.error(e); process.exit(1); });
"""

BLOQUEADOS = ["300", "30", "33bin,/user/vg00.dat,10", "33bin,/user/hub/a01.f3x,100", "32", "34", "310", "00AT^OTA_UPDATE", "AT^OTA_UPDATE",
              "00FI^LS=/user", "FI^RM=/user/vg00.dat", "FI^FORMAT", "07eco", "061/user/hub/a01.f3x\0", "061/nand/system/x\0", "061/user/vg00.dat",
              "061/user/vg01.dat\0", "062 ", "0620", "", "061/user/vg00.dat\0FI^RM"]
BINARIOS = [b"\x40\x00\x00\x00\x04abcd", bytes(b"300")]

pasta = os.path.join(T.BUILD, "teste_serial"); os.makedirs(pasta, exist_ok=True)
js = os.path.join(pasta, "harness.js"); open(js, "w", encoding="utf-8").write(HARNESS)
entrada = {"cenarios": [{"resp": [r.hex() for r in c["resp"]], "pedaco": c["pedaco"]} for c in CENARIOS],
           "bloqueados": [{"texto": t} for t in BLOQUEADOS] + [{"bin": b.hex()} for b in BINARIOS],
           "permitidos": ["061" + CAMINHO + "\0", "062"]}
arq = os.path.join(pasta, "entrada.json"); open(arq, "w", encoding="utf-8").write(json.dumps(entrada))
p = subprocess.run([NODE, js, PAGINA, arq], capture_output=True, text=True, encoding="utf-8", timeout=120)
ok("o núcleo da página roda no Node", p.returncode == 0, p.stderr[-1500:])
saida = json.loads(p.stdout) if p.returncode == 0 else {"cenarios": [{}] * len(CENARIOS), "trava": [], "permitidos": []}

# ---- a mesma leitura que o read_raw do toolkit ----
for c, j in zip(CENARIOS, saida["cenarios"]):
    py = python(c); n = c["nome"]
    ok("%s: mesmos bytes enviados que o read_raw" % n, j.get("enviados") == py["enviados"], (j.get("enviados"), py["enviados"]))
    if n == "soma errada no bloco 2":
        ok("  o read_raw não confere a soma; a página lê até o fim, encerra e acusa", py["dados"] == TEXTO.hex() and "soma errada no bloco 2" in (j.get("erro") or ""), j.get("erro"))
    elif py["erro"]:
        ok("  os dois acusam erro", bool(j.get("erro")), (py["erro"], j))
    elif py["dados"] is None:
        ok("  os dois dizem que o arquivo não existe", j.get("existe") is False and not j.get("erro"), j)
    else:
        ok("  mesmos dados lidos", j.get("dados") == py["dados"] and not j.get("erro"), (j.get("erro"), j.get("dados", "")[:80]))
c0 = saida["cenarios"][0]
ok("sha256 da página = hashlib", c0.get("sha") == hashlib.sha256(TEXTO).hexdigest(), c0.get("sha"))
ok("leitura completa termina com o 062 que encerra a exportação", (c0.get("enviados") or [""])[-1] == b"062".hex(), c0.get("enviados"))

# ---- a trava ----
ok("a trava recusa todos os comandos de gravação, apagar, atualização e fora da lista", len(saida["trava"]) == len(BLOQUEADOS) + len(BINARIOS) and
   all(t["recusado"] and not t["escritos"] for t in saida["trava"]), [t["cmd"] for t in saida["trava"] if not (t["recusado"] and not t["escritos"])])
ok("e deixa passar só a leitura (061/user/vg00.dat\\0 e 062)", [x["escritos"] for x in saida["permitidos"]] == [[("061" + CAMINHO + "\0").encode().hex()], ["303632"]] and
   not any(x["erro"] for x in saida["permitidos"]), saida["permitidos"])

# ---- o texto da página ----
html = open(PAGINA, encoding="utf-8").read()
codigo = re.sub(r"//[^\n]*|<!--.*?-->", "", html, flags=re.S)                          # sem comentários
ok("uma só escrita na porta (.write( e getWriter( uma vez cada)", codigo.count(".write(") == 1 and codigo.count("getWriter(") == 1)
fora = re.sub(r"var BLOQUEADOS = \[.*?\];\s*var BLOQUEADOS_EM_QUALQUER_LUGAR = \[.*?\];", "", codigo, flags=re.S)
ok("os comandos de gravação só aparecem na lista de bloqueio", fora != codigo and not re.search(r"33bin|OTA|AT\^|FI\^|\"30|\"32|\"34", fora),
   re.findall(r".{20}(?:33bin|OTA|AT\^|FI\^).{20}", fora))
ok("nada externo (sem http(s):// em src/href, sem fetch, sem import)", not re.search(r"(src|href)\s*=\s*[\"']?https?:|fetch\(|import\(|<link ", html))
ok("sem endereço Bluetooth no código", not re.search(r"\b([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b", html))
sys.exit(0 if all(res) else 1)
