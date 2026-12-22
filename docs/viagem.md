# App Viagem

Roteiro de viagem na pulseira: a lista dos dias, o roteiro de cada dia com rolagem, o detalhe de cada item, um minimapa estático com os pontos do dia e uma tela com até quatro fusos
(os do JSON de entrada). Não tem GPS: o mapa mostra onde ficam os lugares, não onde você está.

![App Viagem no emulador, com um roteiro fictício](viagem-telas.png)

*Emulador, roteiro fictício (`tests/fixtures/viagem_exemplo.json`), hora simulada em 01/03 11:40, fontes Roboto substitutas (`tools/fontes.py`). Da esquerda para a direita: o
roteiro de hoje com o item em andamento destacado, o detalhe, o minimapa, a lista de dias e os fusos.*

## Como usar na pulseira

- **Abrir:** se a hora estiver ligada e hoje for um dia do roteiro, o app abre direto no roteiro de hoje, rolado até o item em andamento ou o próximo (destacado em verde).
  Senão, abre na lista de dias.
- **Lista de dias:** toque num dia para ver o roteiro. A linha "Fusos" (só com a hora ligada) abre os três relógios.
- **Roteiro do dia:** a primeira linha abre o mapa; as outras são os itens (horário e `#n`, o número do ponto no mapa). Toque num item para ver o detalhe (lugar, ponto e nota).
- **Mapa:** os pontos do dia numerados na ordem do roteiro, ligados por pontinhos, com o norte para cima (o disco preto com N) e uma barra de escala; o ponto do item em andamento fica amarelo. Um lugar que aparece duas vezes no dia
  (o hotel de manhã e à noite) é um ponto só, com o primeiro número. Embaixo, quantos itens ficaram fora do mapa (sem lugar ou sem coordenada).
- **Fusos:** a hora em cada fuso, com "+1" ou "-1" quando o dia muda. A hora lida é a da pulseira; o app supõe que ela está no fuso do dia de hoje (antes e depois
  da viagem, no primeiro fuso, o de casa). Se não estiver, toque em "Pulseira: ..." para trocar (vale até fechar o app).
- **Voltar:** o gesto de voltar sobe uma página; na lista de dias, fecha o app.

O app só lê arquivos: não grava nada, não liga sensor nenhum e não fica rodando depois de fechado.

## Do caderno até a pulseira

### 1. Exportar (no PC, sem relógio)

O JSON de entrada junta os fusos, os dias e os lugares do caderno da viagem: `{"zones": [...], "days": [...], "places": [...]}`, com os dias como o `get_days` do conector os
devolve e os lugares como o `search_places` (com `lat`, `lng`, `country` e `approximate`). `zones` tem de 1 a 4 fusos `{"code": "LE", "off": 120, "name": "Leste"}`
(`off` em minutos em relação ao UTC, já com o horário de verão das datas da viagem); o primeiro é o de casa, e o código de cada fuso é o `country` dos lugares que ficam
nele. Os fusos de uma viagem real ficam só nesse arquivo local, fora do git. O Claude monta esse arquivo pelo conector, só lendo, em `local/viagem/caderno.json`.

```
python -I tools/viagem_export.py local/viagem/caderno.json
```

Saída: `local/viagem/user/vg00.dat` .. `vgNN.dat` e `local/viagem/relatorio.txt`. O relatório lista os itens sem lugar, os lugares sem coordenada, as coordenadas
aproximadas e as notas cortadas. **Esses arquivos têm os dados reais da viagem e nunca vão para o git:** o export recusa gravar dentro do repositório fora de uma pasta
ignorada (`local/`, `build/`). `--sem-hora` grava a chave da hora desligada.

### 2. Levar os arquivos para o PC pessoal

O `build/viagem.f3x` e a pasta `local/viagem/` são ignorados pelo git: um `git pull` no PC pessoal **não** os traz. Copie à mão (pendrive ou uma pasta só sua), para os
mesmos lugares no clone do `fit3-apps` de lá:

- `build/viagem.f3x` (ou compile lá com `python -I tools/build.py viagem`, se o PC pessoal tiver o gcc do Arm);
- a pasta `local/viagem/` inteira (`caderno.json`, `user/`). Com o `caderno.json` dá para exportar de novo lá.

### 3. Instalar e enviar, um passo de cada vez (no PC pessoal, pareado com a pulseira)

No firmware com o hub do toolkit, com o hub já aberto uma vez na pulseira (isso cria a pasta `/user/hub/`), o Galaxy Wearable fechado no celular e a pulseira por perto.
Cada passo testa uma coisa nova; só siga se o anterior deu certo.

**a) O app sozinho** (testa a imagem de 6,8 KB, a maior até agora):

```powershell
$env:F3_ADDR = "AA:BB:CC:DD:EE:FF"        # o endereço da SUA pulseira
cd ..\fit3-toolkit
python -I src/device/f3x_install.py install ..\fit3-apps\build\viagem.f3x
cd ..\fit3-apps
```

Abra o hub e o Viagem: deve aparecer "Arquivo ausente" e "Copie /user/vg00.dat". Volte com o gesto.

**b) A gravação de um arquivo, sem a hora.** O toolkit só grava `.f3x` e o pacote do firmware; `tools/viagem_enviar.py` usa a mesma rotina de gravação (com as pausas e a
releitura do `f3x_install.py`) para `/user/vgNN.dat`. **Gravar fora de `/user/hub/` nunca foi testado num relógio.**

```powershell
python -I tools/viagem_export.py local/viagem/caderno.json --sem-hora
python -I tools/viagem_enviar.py --checar     # confere os arquivos no PC; não conecta
python -I tools/viagem_enviar.py --teste      # envia só o vg00.dat (o índice), lê de volta
```

Abra o app: a lista de dias deve aparecer (cada dia avisa "Arquivo ausente" até o passo c).

**c) Todos os dias:**

```powershell
python -I tools/viagem_enviar.py              # o vg00 de novo e os dias
```

Confira alguns dias, o detalhe e o mapa.

**d) A hora** (a primeira chamada de `rtc_get_time` num relógio):

```powershell
python -I tools/viagem_export.py local/viagem/caderno.json
python -I tools/viagem_enviar.py --teste      # só o índice, agora com H|1
```

Abra o app: antes da viagem ele abre na lista de dias, com a linha "Fusos"; a hora do fuso de casa deve bater com o relógio da pulseira. Se der problema (valores
estranhos, app fechando ao abrir), volte ao índice sem hora (passo b, só o `--teste`); sem a hora, tudo funciona escolhendo o dia e o item à mão.

Depois, para mudar o roteiro: exporte de novo e envie (`--dia 13` manda um dia só). Se o envio falhar com `330` ou sem resposta: reinicie a pulseira e tente de novo
(fit3-toolkit `docs/howto.md`).

## Formato dos arquivos

Texto, uma linha por registro, campos separados por `|`, até 4096 bytes por arquivo, só ASCII de `0x20` a `0x7a` (o que as fontes da pulseira têm, fit3-toolkit
`docs/assets.md`: sem acentos e sem `{ | } ~`). O export troca acentos e símbolos; o app troca por `?` qualquer outro byte.

`/user/vg00.dat`, o índice:

```
VG1
H|1                                   hora: 1 = o app lê o relógio, 0 = nunca
Z|CA|-180|Casa                        fuso: código, minutos em relação ao UTC, nome (até 4; o primeiro é o de casa)
Z|LE|120|Leste
Z|NO|60|Norte
D|01|20300301|LE|Porto Ficticio|Chegada e passeio no porto      dia: número do arquivo, data AAAAMMDD, fuso, cidade, título (até 40)
```

`/user/vgNN.dat`, um dia:

```
VG1|01|20300301|Porto Ficticio|Chegada e passeio no porto        número e data iguais aos do índice, ou o app recusa
E|55|500 m                                                       escala: comprimento da barra em px, rótulo
P|92|159|1                                                       ponto: x, y na área de 232 x 232 px (norte para cima), número mostrado
I|1130|1300|S|Farol Velho|Farol Velho|1|0|Subida de 120 degraus...   item: início HHMM, fim HHMM (vazios se não houver), S parada / L trajeto,
                                                                 título, lugar, índice do ponto (-1 = fora do mapa), 1 = coordenada aproximada, nota
```

Os `P` vêm antes dos `I`. O export calcula a projeção (equiretangular com o cosseno da latitude média, a mesma escala nos dois eixos, 18 px de margem), porque o relógio não tem
ponto flutuante. Só paradas (`stop`) e trajetos (`leg`) do caderno viram itens; seções, notas, links e listas ficam de fora. Coordenadas vêm só do lugar ligado ao item: nada é
estimado. Notas longas são cortadas até o arquivo caber em 4 KB (o relatório avisa).

Limites do app: 40 dias, 40 itens por dia, 24 pontos por dia. Um arquivo que falte, passe de 4 KB, seja de outro dia ou tenha um campo inválido mostra um aviso, sem travar.

## Hora do sistema

`rtc_get_time(int out[9])` em `0x2c0cb8f4` (fit3-toolkit `docs/symbols.csv`, "likely"). Conferido no código do firmware: os chamadores zeram 36 bytes antes da chamada, o
alarme calcula `out[3] * 60 + out[2]` e compara com 1440 (hora e minuto), e a conversão de data recusa `out[5] > 12` e trata `out[6]` como ano completo
(dia `out[4]`, mês 1..12 `out[5]`). **Nunca rodou num relógio.** O app passa 64 bytes zerados e só aceita ano 2024..2099, mês 1..12, dia 1..31, hora 0..23 e minuto 0..59; fora
disso, desliga a hora até fechar.

Os fusos vêm do JSON de entrada: confira neles o horário de verão das datas da viagem (o app só soma minutos).

## A conferir na pulseira

- A hora: o app abre no dia certo? A tela de fusos bate com o relógio da pulseira?
- O fuso da pulseira durante a viagem: o celular muda a hora dela ao chegar? (Se não mudar, troque em "Pulseira: ..." ou desligue a hora.)
- Dias com voo (o fuso do dia é o do último lugar com país): antes de embarcar, o destaque do próximo item pode usar o fuso do destino. A tela de fusos não muda com isso.
- A gravação de `/user/vgNN.dat` pelo `viagem_enviar.py` (`--teste` primeiro).
- O mapa: no emulador, o primeiro círculo de 26 px desenhado no mapa saía preto (causa não achada); por isso o primeiro é o disco do norte, que já é preto. Confira se os pontos saem coloridos.
- Memória: o app pede ao `app_malloc` cerca de 3 KB de estado e até 4 KB para ler cada arquivo; o mapa cria até ~110 objetos.
- Os textos: cortes de título e quebra de linha no detalhe, com as fontes de verdade.
- Ícone: o app usa o ícone padrão do hub (não tem `icon.png`).

## Testes

```
python -I tests/test_viagem.py              # emulador: páginas, rolagem, troca de dia, mapa, fusos, hora desligada, arquivos ausentes e corrompidos
python -I tests/test_viagem_ferramentas.py  # PC: export (ASCII, 4 KB, sem coordenada inventada, privacidade) e travas do envio, com um link falso
python -I tests/shots_viagem.py             # docs/viagem-telas.png
```
