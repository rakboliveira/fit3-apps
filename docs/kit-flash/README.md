# Kit de flash: do PC vazio aos apps rodando na Galaxy Fit3

Guia único para o **PC pessoal (Windows)**: instalar as ferramentas, montar o pacote, testar no emulador, fazer o primeiro flash e instalar todos os apps numa ida só. Uma etapa por vez. Onde está escrito **PARE**, só continue se tudo da etapa estiver certo.

Fontes: [howto.md do toolkit](https://github.com/yksen/fit3-toolkit/blob/ef2adb5f794486fa7167734f23caf98804b2fcb7/docs/howto.md) (procedimento), o relato do primeiro flash num relógio de fábrica no Windows (issue #3 do toolkit) e as regras em [sensores.md](../sensores.md). Os comandos do flash foram ensaiados num relógio simulado, **não numa Fit3 real**.

> **Risco que sobra:** se a Fit3 não ligar depois do flash, não há recuperação conhecida por Bluetooth. Só siga se aceitar perdê-la.
> **Legenda:** ✅ confirmado em fonte, 🔶 deduzido, ❓ incerto.

## Visão geral

| Fase | O que faz | Toca na pulseira? |
|---|---|---|
| A a E | instalar ferramentas, baixar, montar, testar no emulador | não |
| F | checklist pré-flash e preparar a pulseira | sim (reset de fábrica) |
| G | ensaio `--verify` e instalação do firmware | sim, **sem volta** |
| H | instalar os apps `.f3x` | sim |
| I | checklist pós-flash | só confere |
| J | roteiro de gravação do Explorador | sim |
| K | mostradores (fitface-studio) | opcional, por último |

O script [`tools/kit/preparar.py`](../../tools/kit/preparar.py) faz as fases B a E sozinho, perguntando antes de baixar ou instalar. **Ele nunca fala com a pulseira**: no fim só imprime os comandos das fases G e H para você rodar à mão.

---

## A. Instalar as ferramentas (PowerShell)

Use uma pasta curta, sem acento: `C:\fit3`. Use sempre o **PowerShell** (não o Git Bash: ele estraga caminhos como `/nand/...`).

1. **Python 3.12** do python.org (testado: 3.12.4; o toolkit relata 3.11). O Python precisa ter Bluetooth RFCOMM, e o do python.org tem.
   ```powershell
   winget install Python.Python.3.12
   ```
2. **Git**:
   ```powershell
   winget install Git.Git
   ```
3. **Arm GNU Toolchain 15.2.rel1** (`arm-gnu-toolchain-15.2.rel1-mingw-w64-x86_64-arm-none-eabi.zip`, em developer.arm.com, página "Arm GNU Toolchain Downloads"). Descompacte em `C:\fit3\tools\arm-gnu-toolchain` e ponha a pasta `bin` no PATH do usuário. Confira o SHA-256 do zip com o publicado na página (`Get-FileHash`). Aqui o gcc 15.2.rel1 funcionou; o toolkit relata 14.2.1. Com outra versão o `.f3x` sai com bytes diferentes (só o código).
4. **Abra um terminal novo** (o PATH novo não chega aos abertos) e instale os módulos Python:
   ```powershell
   python -m pip install numpy pillow unicorn==2.1.4 capstone
   ```
   Testado: numpy 2.5.3, pillow 12.3.0, unicorn 2.1.4, capstone 5.0.7 e 5.0.9.

Confira: `python --version`, `arm-none-eabi-gcc --version`, `git --version`.

**PARE** se algum comando não for achado.

## B. Clonar os repositórios

```powershell
mkdir C:\fit3 -Force; cd C:\fit3
git clone https://github.com/rakboliveira/fit3-apps
git clone https://github.com/yksen/fit3-toolkit
git -C fit3-toolkit checkout ef2adb5f794486fa7167734f23caf98804b2fcb7
```

O commit `ef2adb5` é o testado; um commit mais novo do toolkit pode mudar endereços ou comandos. Os dois repositórios ficam lado a lado (o `fit3-apps` acha o toolkit em `..\fit3-toolkit`, ou na variável `FIT3_TOOLKIT`).

## C. Firmware original

Precisa de `fit3-toolkit\local\firmware\stock-aza3.bin`, SHA-256 `25e692badec82afe111c517c19c5dbdb1d28c8558c2b027143c43f5c8d05998a`.
O script baixa (depois de perguntar) de `github.com/yuriyurin/fit3-flasher`, repositório de terceiros **sem licença**: a única garantia é o SHA-256. Se preferir, passe a sua cópia com `--firmware`.

**Esse arquivo e tudo gerado dele nunca vão para o git nem para outra pessoa.** Guarde uma cópia: gravá-lo de volta é o caminho de volta (fase L).

## D, E. Script de preparação: pacote, apps e testes

```powershell
cd C:\fit3\fit3-apps
python tools/kit/preparar.py
```

Ele confere ferramentas, toolkit e firmware; gera `hub.bin` (o pacote que vai para a pulseira) e as imagens só para o emulador; compila todos os `.f3x` de `apps/` em `build\`; roda `tools/test.py`; e imprime os comandos finais. Opções: `--sem-download` (nunca baixa), `--so-conferir`, `--sem-testes`, `--refazer`, `--sim`, `--firmware CAMINHO`.

Referência do que deve aparecer (neste PC, 22/12/2026): firmware confere, `hub.bin` com 18.267.962 bytes, e os testes do Explorador (64 + 3) e do nível (30 + 3) passando. Um app novo muda a contagem; o que importa é **nenhum FALHOU**.

**PARE** se houver `[FALTA]`, `FALHOU` ou SHA-256 diferente. Não siga para o relógio.

Opcional: `git config core.hooksPath tools/hooks` neste clone, se for commitar algo (a checagem barra firmware, `.f3x` e endereços Bluetooth).

---

## F. Checklist pré-flash

Marque tudo. É a versão do `passo-a-passo-flash.md`, com os itens do Windows do toolkit.

- [ ] Fases A a E sem erro e **testes passando**.
- [ ] Na pulseira, Configurações > Sobre a pulseira > Informações do software: **`R390XXU0AZA3`**. Outra versão: **PARE**, não há suporte.
- [ ] Samsung Health sincronizado (o reset apaga os dados da pulseira).
- [ ] No Galaxy Wearable, **Relógio mundial ativado**: o hub entra no lugar dele no menu de apps.
- [ ] Pulseira com no mínimo 50% de bateria (ideal 80%+), PC na tomada, suspensão desativada.
- [ ] **Restaurar a pulseira de fábrica** (apaga tudo, inclusive mostradores e apps) e deixar na **tela de boas-vindas**. Num relógio que só rodou o firmware da Samsung, o serviço serial só responde nessa tela ✅.
- [ ] **Bluetooth do celular desligado** e Galaxy Wearable fechado (só um cliente por vez).
- [ ] **Parear a pulseira com o Windows** (Configurações > Bluetooth e dispositivos > Adicionar; ela aparece como "Galaxy Fit3 (xxxx)"). Sem parear, o envio trava no primeiro bloco ✅.
- [ ] Anotar o endereço Bluetooth dela ❓ (a pulseira com o ajuste fica invisível em buscas; com ela pareada, o Windows costuma mostrar o endereço nas propriedades do dispositivo no Gerenciador de Dispositivos, aba Detalhes; o celular pode mostrar na lista de pareados; o toolkit não verificou o que cada versão mostra). **Nunca escreva o endereço em arquivo do repositório**; só na variável de ambiente.
- [ ] **Reiniciar a pulseira** antes do flash (depois de uma sessão interrompida, as escritas dão timeout até reiniciar) ✅.

## G. Flash (comandos impressos pelo script)

```powershell
cd C:\fit3\fit3-toolkit
$env:F3_ADDR = "AA:BB:CC:DD:EE:FF"     # troque pelo endereço real
```

1. **Plano** (não toca na pulseira; valida o pacote no PC):
   ```powershell
   python -I src/device/f3_flash.py local\firmware\hub.bin
   ```
2. **Ensaio** (envia e lê tudo de volta; nada é instalado; ~2 min o envio e ~17 min a leitura):
   ```powershell
   python -I src/device/f3_flash.py local\firmware\hub.bin --upload --verify
   ```
   Só avance se disser que o arquivo é **idêntico**. Se cair no meio, nada foi instalado: reinicie a pulseira e repita.
3. **PARE.** Última chance: bateria, cabo, sem mexer na pulseira. O próximo passo **não tem volta**.
   ```powershell
   python -I src/device/f3_flash.py local\firmware\hub.bin --upload --verify --start-update
   ```
   Digite `FLASH` quando pedir. **Não toque na pulseira** até ela voltar (vários minutos; volta na tela de boas-vindas ✅).

O log (sem os bytes do pacote) fica em `fit3-toolkit\local\logs\`.

## H. Configurar e instalar todos os apps

1. Configurar a pulseira no celular (Galaxy Wearable): **reparear com o celular**, ativar o Relógio mundial.
2. **Abrir o hub na pulseira uma vez** (a entrada que antes era o Relógio mundial). Isso cria `/user/hub`; sem isso a instalação dá `open error:-2` ✅.
3. **Desligar o Bluetooth do celular** e **parear a pulseira com o PC de novo** (ela esquece o PC depois de configurar com o celular) ✅.
4. Instalar, com `$env:F3_ADDR` definido:
   ```powershell
   python -I src/device/f3x_install.py list
   python -I src/device/f3x_install.py install C:\fit3\fit3-apps\build\explorador.f3x
   python -I src/device/f3x_install.py install C:\fit3\fit3-apps\build\nivel.f3x
   ```
   Um comando por app. O script de preparação imprime a lista exata do que ele compilou (inclui apps novos). Cada instalação usa o primeiro espaço livre (16 no total); o mesmo nome atualiza no lugar. Se uma falhar, reinicie a pulseira e repita só ela.
5. Confira com `f3x_install.py list` e abra cada app na pulseira.

Para remover um app: `f3x_install.py remove --slot N`, ou pressione e segure a linha dele no hub.

## I. Checklist pós-flash

O relógio ainda precisa fazer o que fazia. Em cada item, **só vale se repetir depois de sair dos apps** (o risco é um app deixar um sensor desligado; ver [sensores.md](../sensores.md)).

- [ ] **Passos** contando: ande ~50 passos e veja o contador subir.
- [ ] **Batimentos** no próprio relógio (medição manual no app de frequência cardíaca) com valor plausível.
- [ ] **Notificações** do celular chegando na pulseira (mande uma mensagem de teste).
- [ ] **Levantar o pulso acende a tela** (o Explorador nunca usa o sensor 14, mas confira).
- [ ] Abra o **Explorador**, entre em Batimentos e Acelerômetro, **saia pelo botão voltar**; abra o **Nível**, saia.
- [ ] **Repita** os três primeiros itens agora: passos, batimentos e notificações.
- [ ] Reinicie a pulseira uma vez e repita de novo.

Se algo parar de funcionar depois de um app: reinicie a pulseira (restaura os contadores do hub de sensores) e **anote qual app e qual sequência**; não instale mais nada até entender. **PARE** em qualquer falha.

## J. Roteiro de gravação do Explorador

Como funciona: toque num sensor, depois em **Gravar**. A gravação guarda os dados em RAM e escreve **um arquivo de no máximo 4 KB** em `/user/expNN.bin` quando enche ou quando você para (NN = id do sensor; 99 = luz). Gravar o mesmo sensor de novo **substitui** o arquivo: baixe antes de repetir. A taxa em que os dados chegam não é conhecida (o app mostra na tela): se o arquivo enche rápido, a gravação para sozinha, e o tempo abaixo é só um teto.

Um sensor por vez, sempre saindo do app entre eles. Use o relógio **bem ajustado no pulso**, sem balançar quando a gravação é do óptico.

| # | Sensor (id) | O que fazer | Tempo (teto) | Para que serve |
|---|---|---|---|---|
| 1 | Batimentos (6) | parado, sentado | 30 s | confirmar o BPM no relógio real (issue #2 do toolkit) |
| 2 | Pulso bruto (9) | parado, braço apoiado | 30 s | decifrar o formato óptico bruto |
| 3 | Var. cardíaca (8) | parado, respirando normal | 60 s | confirmar se são intervalos entre batidas |
| 4 | Oxigênio (7) | parado, braço apoiado | 30 s (pode demorar a dar leitura) | testar o SpO2 pronto |
| 5 | Oxig. bruto (11) | parado, braço apoiado | 30 s | decifrar o óptico do oxigênio |
| 6 | Acelerômetro (0) | 10 s parado sobre a mesa, 10 s andando, 10 s chacoalhando | 30 s | eixos e unidade; confirmar o sinal dos eixos |
| 7 | Giroscópio (1) | girar o pulso devagar nos três eixos | 20 s | confirmar se existe |
| 8 | Barômetro (3) | 30 s parado, subir um andar de escada, 30 s parado | ~2 min | pressão e temperatura (ainda só simulador) |
| 9 | Luz (99) | luz da janela, depois cobrir com a mão | 20 s | conferir lux |

Cuidados: **um arquivo de até 4 KB por vez** (a regra de segurança do projeto; gravações de 2 KB a cada toque reiniciaram a pulseira em outros projetos). Se a pulseira reiniciar, **PARE** e anote o sensor.

**Baixar** (só leitura): feche o app na pulseira, desligue o Bluetooth do celular, deixe a pulseira pareada com o PC, defina `$env:F3_ADDR`:
```powershell
cd C:\fit3\fit3-apps
python -I tools\explorador_baixar.py
```
Os arquivos vão para `gravacoes-<data>-<hora>\` (ignorada pelo git: são dados seus, **não commitar**). Para ler:
```powershell
python -I tools\explorador_leitor.py gravacoes-AAAA-MM-DD-HHMM\exp06.bin
```
(O leitor cria `expNN-registros.csv` e `expNN-serie.csv` ao lado; também ignorados pelo git.) O baixador espera uns 3 s entre arquivos e avisa "ainda não gravado" para os que faltam. Se uma leitura falhar logo depois de outra, espere e rode de novo.

## K. Mostradores (fitface-studio): decisão e ordem

**Pergunta:** o flash do firmware modificado apaga os mostradores 201–250 enviados pelo fitface-studio?

O que sabemos:
- ✅ **O primeiro flash exige reset de fábrica** (fase F), e o reset apaga tudo da pulseira. Então os mostradores que você tiver hoje **se perdem de qualquer jeito**, antes do flash. Testar um mostrador antes só serviria de comparação.
- ✅ O toolkit (issue #1) relata que um **mostrador instalou pelo Galaxy Wearable** com o firmware modificado, com os dois ajustes de Bluetooth (modo "conectável", não "visível").
- ❓ **Não se sabe** se o fitface-studio funciona com o firmware modificado, nem se um **segundo** flash (sem reset) preserva os mostradores 201–250. Nem se sabe como desfazer um mostrador ruim (a reversão não está documentada; um arquivo grande demais pode reiniciar o relógio em loop até o reset). Nada disso foi testado num relógio real.
- ❓ O fitface-studio usa o **mesmo canal SPP** do toolkit (um cliente por vez) e exige soltar o plugin da Samsung no celular e restaurá-lo depois.

**Ordem recomendada:**
1. Fases A a J completas e estáveis (checklist pós-flash repetido).
2. **Só depois**, e opcional, testar **um** mostrador com o fitface-studio, no celular. Um por vez, com a pulseira carregada.
3. Repetir o checklist pós-flash depois do mostrador (passos, batimentos, notificações) e conferir se os apps continuam abrindo.
4. **Não reflashar** com mostradores que você quer manter, até saber se o reflash preserva. Antes de qualquer segundo flash, assuma que eles se perdem.

O APK do fitface-studio vem só da página de Releases dele no GitHub (v0.3.2, SHA-256 publicado no próprio release). Não instale outros.

## L. Depois, e como voltar

- **Segurança:** com os ajustes de Bluetooth, qualquer pessoa por perto que saiba o endereço pode ler e gravar arquivos na pulseira e **enviar firmware** (só há CRC, sem assinatura). Evite usá-la no escritório. Para fechar a porta, gere o pacote final com `--no-bluetooth-patches` (não testado numa pulseira) e grave por último; depois disso não se instala mais nada sem reset de fábrica, e os apps já instalados continuam.
- Não aceite atualizações da Samsung e **não remova a pulseira** no Galaxy Wearable (parear de novo exige reset de fábrica, que apaga os apps). Se o link falhar, use "Desconectar" ou ligue e desligue o Bluetooth do celular.
- Não conte com detecção de queda nem SOS enquanto testa.
- Voltar ao original: repetir a fase G com `local\firmware\stock-aza3.bin` no lugar do `hub.bin`. Só funciona se ela ainda ligar.
- **Nunca** use os comandos `FI^...` do firmware (existem `FORMAT`, `RM`...).

## Solução de problemas rápida

| Sintoma | O que fazer |
|---|---|
| `WinError 10060` ao conectar | Bluetooth do celular desligado e Wearable fechado; parear o PC de novo |
| Envio trava no primeiro bloco | pulseira não pareada com o Windows |
| Escrita dá timeout após uma sessão interrompida | reiniciar a pulseira |
| `open error:-2` ao instalar app | abrir o hub na pulseira uma vez |
| `gcc` não achado | terminal novo (PATH) |
| Teste falha só neste PC | rode `python -I tools/test.py` de novo; mande a saída para o Claude Code |
