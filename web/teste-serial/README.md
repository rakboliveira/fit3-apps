# Teste Web Serial (só leitura)

Esta página responde a uma pergunta: o Chrome do Android consegue falar com a pulseira pelo Web Serial (Bluetooth RFCOMM)? Se sim, o PWA do Caderno da Viagem pode mandar o roteiro direto para a pulseira. Se não, o caminho é um app Android ponte.

A página **só lê**. Ela pede o `/user/vg00.dat` e o lê até o fim. Não tem nenhum comando de gravação, de apagar ou de atualização: uma trava no código recusa tudo que não é a leitura, e o teste `tests/test_teste_serial.py` confere isso.

Endereço, depois de ativar o GitHub Pages (Settings → Pages → Deploy from a branch → `main` / `(root)`):
https://rakboliveira.github.io/fit3-apps/web/teste-serial/

![QR code da página](qrcode.svg)

## Antes

- **Chrome atualizado.** Pelo caniuse, o Web Serial no Chrome Android aparece só a partir da versão **159**. Se o passo 1 disser que `navigator.serial` NÃO existe, tente o Chrome Beta, Dev ou Canary da Play Store, que são apps separados e não mexem no seu Chrome. (As fontes divergem sobre a versão: 137, 158 ou 159. O diagnóstico da página é o que vale.)
- **Galaxy Wearable fechado.** Ou com "Dispositivos próximos" do plugin da pulseira desligado: a pulseira atende um cliente por vez.
- **Pulseira pareada com o celular**, como já está. O Web Serial só enxerga aparelhos pareados.
- Tenha o `vg00.dat` do PC por perto, para comparar o tamanho e o SHA-256.

## Na página

1. **Diagnóstico:** aparece sozinho. Confira se diz "navigator.serial existe".
2. **A: UUID da pulseira:** escolha a pulseira na lista. Se ela não aparecer, cancele e tente a **B**, a **C** e a **D**, nessa ordem. Anote o que aparece na lista de cada uma.
3. **Abrir e ler vg00.dat:** abre a porta e lê na hora. Se der erro, toque em **Fechar** e tente uma vez com **Abrir** e depois **Ler** separados.
4. **Fechar:** sempre, no fim e depois de qualquer erro. Se "porta fechada" não aparecer no log, feche a aba do Chrome.

## O que me mandar

- O log inteiro: o botão **Copiar o log**, colado na conversa.
- O que apareceu na lista de cada variante (A, B, C, D) que você tentou.
- Se a leitura deu certo, o tamanho e o SHA-256 do `vg00.dat` do PC, para comparar. No PowerShell:

```powershell
Get-FileHash -Algorithm SHA256 <caminho do vg00.dat>
```

## Voltar ao normal

- Reabra o Galaxy Wearable (ou religue "Dispositivos próximos").
- Se o Wearable ficar em "Atualizando informações" ou não conectar, reinicie a pulseira.
- **Nunca use "Remover" da pulseira no Wearable.**

## Para quem mexer no código

- Tudo em um arquivo, sem nada externo. O bloco `<script id="nucleo">` tem só a lógica (protocolo e trava). O teste roda exatamente esse bloco no Node e compara com o `read_raw` do fit3-toolkit (`src/device/f3_link.py`).
- Leitura (`docs/protocol.md` do toolkit): `061<caminho>\0` → `0x40` + tamanho (32 bits, big endian); `062` por bloco → `0x40` + n, n bytes, soma dos bytes (32 bits, big endian); e um último `062` encerra. Não há CRC32 na leitura.
- A trava aceita só `061/user/vg00.dat\0` e `062`. Ela também bloqueia pelo começo: `3…`, para gravação (`300`, `33bin`, `32`, `34`); `00…`, para `00AT^OTA_UPDATE`; e `07`, `AT^`, `FI^` (o `FI^` inclui `FORMAT`, `RM`, `RMDIR`). Não afrouxe a trava nesta página.
