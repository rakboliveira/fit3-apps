# Contador de repetições com BPM

`apps/contador/contador.c`. Conta as repetições pelo acelerômetro, mostra o BPM ao vivo e grava um resumo de cada série em `/user/contador.txt`.
Testado só no emulador (`tests/test_contador.py`, `tests/test_contador_host.py`). Nada aqui foi conferido num relógio de verdade.

![Contador no emulador: esperando, no meio de uma série, série salva, sem acelerômetro](contador-telas.png)

## Uso

- Ao abrir, liga o acelerômetro (sensor 0) e os batimentos (sensor 6) no mesmo estado (`lib/f3_sensor.h`). Ao sair, um `unlisten` de cada.
- A tela mostra a série, as repetições, o BPM (`-- bpm` sem leitura nos últimos 10 s) e um aviso.
- Cada repetição dá uma vibração curta (`VIBE_REP`).
- **Fechar a série:** o botão "Fim da serie", ou 20 s sem repetição (`PAUSE_MS`). Fecha com três pulsos e grava o arquivo.
  - pelo botão, grava a partir de 1 repetição;
  - pela pausa ou ao sair do app, só com 2 ou mais (`MIN_REPS`). Uma repetição solta, como ajeitar o peso, é descartada.
- Sem o sensor 6, ou com o `listen` dele recusado, o app conta normalmente e grava BPM 0.

## Como uma repetição é detectada

1. **Uma amostra a cada 50 ms.** O callback guarda as leituras num anel de 32 (só copia palavras). O tick tira a média das leituras novas. O resultado não depende da taxa do sensor, que o app não pode mudar: os testes contam a mesma série a 12,5, 25, 50 e 100 Hz.
2. **Tirar a gravidade.** Em cada eixo, a média rápida (constante de ~0,2 s) menos a média lenta (~1,6 s), com contas inteiras e deslocamentos. Sobra o movimento entre ~0,1 e ~0,8 Hz, a faixa das repetições.
3. **Escolher o eixo.** O primeiro eixo que passa de `TH_MIN` (0,08 g) fica preso para a série. Ele é solto depois de 8 s parado (`REP_GAP_MS`).
4. **Contar.** Uma repetição é o sinal ir além do limite para um lado e depois além do limite para o outro (histerese). Depois da primeira, o limite sobe para 40% do pico anterior (`TH_PCT`), para que as ondulações no meio do movimento não contem. Duas repetições a menos de 0,8 s (`REP_MIN_MS`) contam como uma.

Com isso o app pega tanto o pulso que **gira** quanto o que **sobe e desce**:
- na rosca bíceps, a gravidade troca de eixo e o módulo da aceleração fica em 1 g, então um detector só pelo módulo erraria;
- no agachamento ou no desenvolvimento, a mão sobe e desce cerca de 50 cm, o que dá uns 0,16 g.

A repetição é contada na **volta** do movimento: na rosca, quando o peso desce.

## Limites

- **Exercícios em que o pulso não se mexe** não contam: leg press, cadeira extensora, bicicleta, prancha.
- **Andar e correr contam como repetições**: o braço balança no mesmo ritmo. Se a pausa vier depois, a série é gravada. Use o botão para fechar antes de andar, ou saia do app.
- **Virar o pulso e voltar** (ida e volta) até ~8 s antes da primeira repetição, no mesmo sentido da rosca, conta 1 repetição a mais: é igual a uma repetição. No sentido contrário, ou só mudar de posição e ficar, não conta. Os dois casos estão medidos em `tests/test_contador.py`.
- **Pulseira frouxa** ou batidas fortes no aparelho podem contar uma repetição a mais. Movimentos muito curtos, abaixo de ~0,08 g, não contam.
- **Repetições com mais de 8 s** (uma isometria longa) perdem o eixo e podem não contar.
- **O BPM do pulso durante o exercício é ruim** em qualquer pulseira: o movimento atrapalha o sensor óptico. Leituras fora de 30 a 230 são ignoradas.
  - Também não se sabe se o sensor 6 entrega leituras sem mudar o modo, e o app não muda (é compartilhado com o relógio).
- **A vibração a cada repetição sacode o acelerômetro.** No emulador, rajadas de ±15 m/s² não mudaram a contagem; no relógio, ainda falta conferir. Se atrapalhar, `VIBE_REP 0`.
- **Sem data:** a função do relógio do sistema tem assinatura desconhecida (`fit3-toolkit/docs/details.md`). O arquivo guarda só o número do treino e as durações.

## Calibrar com gravações reais

1. No relógio, grave com o Explorador o **acelerômetro** durante **2 ou 3 repetições** de um exercício, contando em voz alta.
   - Cada gravação do Explorador para em 4 KB: no acelerômetro, ~240 leituras. Isso dá ~5 s a 50 Hz ou ~10 s a 25 Hz; a taxa real ainda não é conhecida, e a primeira gravação mostra.
   - Faça várias gravações por exercício: algumas começando parado, uma pegando o peso, e uma andando.
   - Para gravar séries inteiras, o Explorador precisaria de um modo de gravação longa, com a média a cada 50 ms como faz o contador (fica para depois).
2. No PC:

```
python tools/explorador_leitor.py exp07.bin                  # cria exp07-serie.csv
python tools/contador_sim.py exp07-serie.csv                 # conta com os #define atuais do contador.c
python tools/contador_sim.py exp07-serie.csv TH_MIN=600 REP_MIN_MS=700
```

3. `contador_sim.py` faz as mesmas contas inteiras do app e lê os `#define` de `apps/contador/contador.c`. Os testes conferem que ele conta igual ao app no emulador.
   - Ajuste os valores até contar certo em todos os exercícios.
   - Confira também uma gravação de caminhada e outra parado: a parada tem de dar 0.
   - Depois, copie os valores para o `.c` e rode `python -I tools/test.py`.
4. As gravações são dados de saúde: ficam fora do git (a checagem de commit recusa `.bin` e `.csv` de gravações).

## O arquivo `/user/contador.txt`

Texto ASCII, linhas terminadas em `\n`. É curto o bastante para virar a mensagem da futura ponte com o celular.

```
CNT1
T1 S1 R10 M101 X110 D24
T1 S2 R8 M100 X100 D18
T2 S1 R12 M0 X0 D30
```

| Campo | Significado |
|---|---|
| `CNT1` | primeira linha: formato, versão 1 |
| `T` | treino: cada abertura do app que grava alguma série. Começa em 1; é o maior `T` do arquivo + 1 |
| `S` | série dentro do treino, a partir de 1 |
| `R` | repetições |
| `M` | BPM médio na série (arredondado); 0 = nenhuma leitura |
| `X` | BPM máximo na série; 0 = nenhuma leitura |
| `D` | duração em segundos, do começo do primeiro movimento até a última repetição |

Cada linha tem o formato `<letra><inteiro>` separado por espaço, sempre nessa ordem.

- Quem lê deve **ignorar letras que não conhece**: versões futuras podem acrescentar campos sem mudar o `CNT1`. Uma mudança que quebre isso troca para `CNT2`.
- O app regrava o arquivo inteiro (no máximo 2 KB, ~80 séries) só ao fechar uma série, ou ao sair com uma série aberta. Uma linha cortada no fim é descartada ao abrir.
- Passando de 2 KB, sai o treino mais antigo inteiro. Se só sobrou o treino atual, sai a série mais antiga.
- Um arquivo que não começa com `CNT1` é substituído quando a primeira série fecha.

Para converter em CSV no PC: `python tools/contador_csv.py contador.txt` cria `contador.csv` com as colunas `treino, serie, repeticoes, bpm_medio, bpm_maximo, duracao_s`. BPM 0 vira vazio.
