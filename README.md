# fit3-apps

Apps nativos (`.f3x`) para a Samsung Galaxy Fit3 (SM-R390, firmware **R390XXU0AZA3**), feitos sobre o [fit3-toolkit](https://github.com/yksen/fit3-toolkit). Vários apps pequenos que compartilham um núcleo comum (`lib/`).

| App | O que faz | Situação |
|---|---|---|
| `apps/explorador` | uma tela por sensor, valores ao vivo e gravação dos dados brutos (até 4 KB) em `/user/expNN.bin` | emulador (64 + 3 verificações); não testado no relógio |
| `apps/nivel` | nível de bolha com o acelerômetro; "Zerar" guarda o zero em `/user/nivel.bin` | emulador (30 + 3 verificações); não testado no relógio. Sentido dos eixos a confirmar |
| `apps/contador` | contador de repetições com BPM; resumo das séries em `/user/contador.txt`, que `tools/contador_csv.py` converte em CSV ([docs/contador.md](docs/contador.md)) | emulador (60 + 4 verificações); não testado no relógio. Limites a calibrar com gravações reais |
| `apps/viagem` | roteiro de viagem: dias, itens com detalhe, minimapa estático dos pontos e a hora em até quatro fusos; lê `/user/vgNN.dat` gerados por `tools/viagem_export.py` e enviados por `tools/viagem_enviar.py` ([docs/viagem.md](docs/viagem.md)) | emulador; não testado no relógio. Leitura da hora e gravação dos arquivos a conferir |

![Nível de bolha no emulador: plano, inclinado, na borda, sem sensor](docs/nivel-telas.png)

*Emulador, com fontes Roboto substitutas (tools/fontes.py).*

## Pastas

| Pasta | Conteúdo |
|---|---|
| `apps/<nome>/` | `<nome>.c` (um arquivo por app) e `icon.png` (64 x 64) |
| `lib/` | headers comuns: sensores com segurança (`f3_sensor.h`), números sem ponto flutuante (`f3_num.h`), arquivos de até 4 KB (`f3_file.h`), componentes de tela (`f3_ui.h`) |
| `tests/` | testes no emulador do toolkit, com o código real do firmware |
| `tools/` | build, testes, checagem de commit e scripts de PC do Explorador, do Contador e do Viagem |
| `docs/` | regras dos sensores, como montar o ambiente e testar |

## Uso rápido

```
python -I tools/build.py          # build/<app>.f3x
python -I tools/test.py           # build + todos os testes de emulador
```

Precisa do fit3-toolkit ao lado desta pasta (`../fit3-toolkit`) ou em `FIT3_TOOLKIT`, e das imagens de teste que o toolkit gera a partir do **seu** firmware: [docs/testes.md](docs/testes.md).
Instalar no relógio é com o `f3x_install.py` do toolkit, num firmware com o hub dele. Do PC vazio ao primeiro flash: [docs/kit-flash/README.md](docs/kit-flash/README.md) e `python tools/kit/preparar.py`.

## Avisos

- O firmware da Samsung e qualquer arquivo gerado a partir dele **nunca** entram neste repositório. O `.gitignore` e a checagem de commit (`tools/check_commit.py`) bloqueiam binários, firmware, apps compilados, gravações de sensores e endereços Bluetooth.
- Um app instalado roda sem proteção nenhuma: leia o código antes. As regras de segurança dos sensores estão em [docs/sensores.md](docs/sensores.md).
- Não é aparelho médico.

## Licença

Apache License 2.0 ([LICENSE](LICENSE)), a mesma do fit3-toolkit.
