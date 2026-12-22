# fit3-apps: contexto para o Claude Code

Apps `.f3x` para a Galaxy Fit3 (SM-R390, firmware R390XXU0AZA3) sobre o fit3-toolkit. Responda em português do Brasil, de forma direta.

- **Repositório público.** Nada de dados pessoais, endereço Bluetooth (só pela variável `F3_ADDR`), gravações reais de sensores, firmware ou arquivos gerados a partir dele. A checagem `tools/check_commit.py` roda antes de cada commit (`git config core.hooksPath tools/hooks`).
- **Regras dos sensores:** [docs/sensores.md](docs/sensores.md). Use sempre `lib/f3_sensor.h` (`sensor_on` / `sensor_off`), nunca `listen` / `unlisten` direto.
- **Build e testes:** [docs/testes.md](docs/testes.md). Todo app tem teste de emulador; `python -I tools/test.py` precisa passar inteiro.
- **Um `.c` por app.** Código comum vai em `lib/` como header com funções `static` (macro `H` do `ui.h`). Sem globais graváveis, sem float, sem divisão de 64 bits.
- **Nunca rodar comandos de Bluetooth** (`f3_flash.py`, `f3x_install.py`, `f3_pull.py`, `tools/explorador_baixar.py`) sem pedido explícito, e só no PC que fala com o relógio.
- O fit3-toolkit é de terceiros: não alterar os arquivos versionados dele.
