# Ambiente, build e testes

## Uma vez por máquina

1. Clonar o fit3-toolkit ao lado desta pasta (`../fit3-toolkit`; ou defina `FIT3_TOOLKIT`). Testado no commit `ef2adb5`.
2. Python 3.11+ com `numpy pillow unicorn capstone`, e o `arm-none-eabi-gcc` (Arm GNU Toolchain) no PATH.
3. O seu firmware original `stock-aza3.bin` em `fit3-toolkit/local/firmware/` (SHA-256 `25e692badec82afe111c517c19c5dbdb1d28c8558c2b027143c43f5c8d05998a`). Ele nunca vem para este repositório.
4. Gerar as imagens que o emulador usa (dentro do `fit3-toolkit`):

```
python -I src/build_firmware.py local/firmware/stock-aza3.bin local/firmware/hubtest.bin --hub counter --no-native-transitions
python -I src/firmware/fwx.py local/firmware/hubtest.bin main local/re/main-hubtest.bin
```

   Os testes `*_host.py` usam também `local/re/main-hubhost.bin`, gerado como em `src/emu/test_host.py` do toolkit (pacote `--hub counter,dice`).

5. Ligar a checagem de commit neste repositório (o git não versiona os hooks):

```
git config core.hooksPath tools/hooks
```

## Dia a dia

```
python -I tools/build.py [app ...]     # apps/<app>/<app>.c -> build/<app>.f3x
python -I tools/test.py                # build + todos os testes
python -I tests/test_nivel.py          # um teste só (usa build/nivel.f3x)
```

O build usa as funções do toolkit (`f3x.compile_app`, `f3x.pack`) e passa `lib/` como pasta de headers. Ele não escreve nada dentro do toolkit.

## Um app novo

1. `apps/<nome>/<nome>.c` com `#include "ui.h"` e os headers de `lib/` que usar, terminando em `APP_EXPORT(<nome>, "Nome", 0, create, back, destroy)`.
2. `apps/<nome>/icon.png`, 64 x 64 com transparência (opcional).
3. `tests/test_<nome>.py`: abra o app com `tests/sensor_rig.py` e confira, no mínimo, um `listen` e um `unlisten` por sensor em todas as saídas, nenhuma mensagem de taxa ou modo, e as gravações com no máximo 4 KB.

## Capturas de tela

As capturas precisam das fontes que o firmware carrega. As do relógio são da Samsung e não vêm para cá; `tools/fontes.py` gera substitutas a partir do Roboto oficial
(Apache-2.0, `roboto-unhinted.zip` da versão v2.138 em github.com/googlefonts/roboto) com o `lv_font_conv` (npm, versão 1.5.3), nos mesmos nomes `FONT_ROBOTO_*`, em `local/fonts/` (ignorada pelo git):

```
npm install --prefix <pasta> lv_font_conv@1.5.3
python -I tools/fontes.py <pasta do Roboto> <pasta>/node_modules/.bin/lv_font_conv.cmd
python -I tests/shots_nivel.py          # docs/nivel-telas.png
```

O texto sai um pouco diferente do relógio (outra conversão do Roboto); o layout e as cores são os do firmware. O emulador não desenha caixas quadradas sem arredondamento: todo ponto ou marca usa raio.
