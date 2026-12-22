# Sensores: o que se sabe e as regras

Lido no código do firmware R390XXU0AZA3; nada aqui foi testado num relógio de verdade, salvo onde indicado.

## O serviço de sensores

| Endereço | Função |
|---|---|
| `0x2c0f036c` | `listen(id, callback)` → 0 = ok |
| `0x2c0f03f0` | `unlisten(id, callback)` |
| `0x2c0f04a0` / `0x2c0f04e4` | taxa / modo: **compartilhados com as funções do próprio relógio; nenhum app usa** |
| `0x20109f08` | máscara dos sensores que o hub tem (bit 31 = hub pronto) |
| `0x200f9b14` | último valor de luz em lux (u16); a luz **não** passa pelo hub |

O callback recebe um registro: byte 0 = id do sensor, dados a partir do byte 8.

| ID | Sensor | Bytes | Conteúdo | Situação |
|---|---|---|---|---|
| 0 | acelerômetro | 32 | 3 floats X Y Z (m/s²) | lido em relógio real por outros projetos |
| 1 | giroscópio | 32 | 3 floats | não confirmado |
| 3 | barômetro | 16 | float hPa + float °C | só simulador |
| 6 | batimentos | 24 | int BPM no início | relógio real (issue #2 do toolkit) |
| 7 | oxigênio (SpO2) | 32 | int no início | não testado |
| 8 | variabilidade cardíaca | 32 | 6 ints, provavelmente intervalos entre batidas | não testado |
| 9 | óptico bruto (pulso) | 48 | 12 ints; formato desconhecido | não testado |
| 10 | no pulso | 1 | byte | não testado |
| 11 | óptico bruto (oxigênio) | 48 | 12 ints; formato desconhecido | não testado |
| 12 | uso bruto | 24 | ints | não testado |
| 14 | levantar o pulso | — | evento | **não usar** |

## Regras (não quebrar)

`lib/f3_sensor.h` garante as três primeiras; as outras são de cada app.

1. **Um `unlisten` para cada `listen` que retornou 0, nunca mais.** O hub conta os usuários de cada sensor e aceita um `unlisten` que não corresponde a nada, baixando a contagem. Um `unlisten` a mais desliga o sensor para o contador de passos ou o monitor de batimentos do relógio até reiniciar. Use `sensor_on` / `sensor_off`.
2. **Sensor 14 nunca.** O firmware original escuta por ele; sair do app desligaria o "levantar para acender". `sensor_on` recusa.
3. **Não mudar taxa nem modo.** São compartilhados. O `lib/` não tem essas funções.
4. O callback roda na tarefa de sensores: **só copia palavras**. Nada de LVGL, arquivo ou alocação. Tudo o que ele escreve fica dentro do bloco do app.
5. **Um arquivo de no máximo 4 KB por vez**, e raramente (ao parar, ao sair, ou num toque). No relógio, gravações de 2 KB a cada toque reiniciaram a pulseira. `file_save` recusa mais de 4 KB.
6. Sem ponto flutuante e sem divisão de 64 bits (não há libgcc): `milli()` converte os floats com inteiros.
7. Sem variáveis globais graváveis. A "caixa postal" de `f3_sensor.h` é uma palavra `const volatile` da própria imagem, que fica na RAM quando o app é instalado: por isso um app com sensores **só funciona como `.f3x`**.
8. Nada roda no boot. Nunca mexer no código de boot nem no triplo clique do botão (SOS).
9. **Dois sensores ou mais: um estado só.** Há uma caixa postal por app. Cada sensor tem o seu `SensorLink`, todos ligados com `sensor_on` e o **mesmo** estado (outro estado recebe `SENSOR_BUSY`), e o callback separa pelo byte 0. Para desligar, use `sensors_off` com todos de uma vez: `sensor_off` sozinho zera a caixa e cega os outros. Um `listen` que falha não mexe na caixa dos sensores já ligados. Exemplo: `apps/contador` (acelerômetro + batimentos); teste: `tests/test_lib_dois_sensores.py`.
10. O callback pode estar rodando quando o app fecha: `destroy` desliga o sensor primeiro e não libera o bloco se `busy` estiver ligado.

## O que um app `.f3x` pode fazer

Respostas lidas no toolkit (commit `ef2adb5`):

| Pergunta | Resposta | Fonte no toolkit |
|---|---|---|
| Ler arquivo de `/user/` | sim | `src/watch/ui.h:158-162` (`blob_load`); o hub lê arquivos no relógio (`docs/status.md:27` e `29`) |
| Vibrar | sim: `motor_once(id, 1)`, 1 = curta, 4 = três pulsos | `docs/details.md:102`; usado no relógio (`docs/status.md:26`) |
| Som | não conhecido: nenhuma função de áudio nos docs (não prova que a pulseira não tenha) | `docs/symbols.csv`, `docs/details.md` seção 4 |
| Rodar depois de sair do app | não: ao sair, o código do app é liberado | `src/watch/hub.c:96-99`, `docs/f3x.md:44` |
| Timer com a tela apagada, app aberto | sim, visto no relógio | `docs/ble.md:37-38` |
| Código comum entre apps | um `.c` por app; código comum em headers com funções `static` | `src/f3x/f3x.py:69-73`, `src/watch/ui.h:2-9` |
