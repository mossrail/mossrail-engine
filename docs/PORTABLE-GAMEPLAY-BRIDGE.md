# Campanhas enviadas por eventos do runtime Web

O player WebAssembly portátil pode conectar um perfil declarativo ao
adaptador de [missões e inventário](GAMEPLAY-QUEST-INVENTORY.md). O player
entrega exatamente o relatório de cada quadro concluído (loop jogável e
replay), incluindo eventos C++ como `interact` com `actor` e `goal`.
Não há polling da interface nem eventos inventados a partir do texto do
HUD. O HTML básico, sem extensão configurada, fica sem essa campanha.

## Empacotar e inspecionar

Com uma exportação portátil feita usando o host atual:

```sh
python3 tools/mossrail_gameplay_portable.py \
  --entry CAMINHO_DO_BUILD/index.html \
  --profile fixtures/portable-gameplay/ronda-neon.json \
  --out ronda-campanha.html
```

A ferramenta não altera o build de entrada, não sobrescreve arquivos e
preserva o bloco WASM do HTML. Confere o código do host no HTML,
não a origem do jogo; selecione uma exportação local confiável que
corresponda ao perfil. O novo HTML funciona sem rede. Inspecione a sessão
em código com `OficinaPortable.extensions().gameplay`: o resultado da
extensão inclui diário, itens, moedas, regras once já aplicadas, últimos
64 recibos e falha do adaptador, se houver.

O perfil v1 informa `gameplay` (catálogos e recompensas), `start_quests`,
`initial_coins` opcional e até 32 `rules`. Uma regra compara
`match.type` e, se declarados, `match.actor`/`match.item` por valor exato.
As saídas são `inventory` (grants de item) ou `quest` (evento e alvo
opcional). Eventos reservados `inventory.*` só nascem de operações
reais do inventário, inclusive objetivos que esperam uma aquisição.
`once` é verdadeiro por padrão, por sessão e regra. Para ações repetíveis,
use `once:false`. Eventos são processados na ordem da engine e regras na
ordem do arquivo. Se uma transação falhar, nenhum efeito daquele quadro
é publicado; o adaptador para até o reset, reporta o motivo e o jogo
continua rodando. Um quadro repetido não duplica efeitos e lacunas não
são mascaradas.

A composição com o adaptador de grafo é opt-in: empacote **grafo primeiro**,
depois passe o HTML resultante como `--entry` desta ferramenta.
Ela acrescenta `gameplay` depois das extensões preexistentes. Os dois
snapshots são independentes: uma falha do grafo não reverte a missão, e
uma falha da missão não altera o grafo. Não rode o empacotador de grafo
depois deste passo: ele recria o HTML do build-base.

## Prova e limites

```sh
node tests/test_mossrail_portable_gameplay.cjs
CHROMIUM=/caminho/chromium python3 tests/test_mossrail_portable_gameplay.py \
  --entry CAMINHO_DO_BUILD/index.html
# Para o HTML base já empacotado com grafo, acrescente --expect-visual-script.
```

Ronda Neon entrega um selo pela interação real com Keeper no quadro 19,
e o gatilho de chegada do runtime conclui a missão no quadro 178 e concede
medalha e cinco moedas. O teste compara o replay de 200 quadros (estado,
hash de pixels e hash de áudio) com o mesmo WASM sem o bridge, testa reset
e repete uma interação pelo loop teclado/RAF real do Chromium offline.
O teste Node cobre regra única, recusa de evento reservado, lacunas e
rollback do quadro inteiro se o prêmio não couber. Chromium não equivale
a Android físico.

É uma integração local de sessão, não autoridade de servidor ou
antitrapaça. Não inclui save restaurável da sessão, edição visual de
missões, UI própria de diário, persistência entre cenas, suporte nativo
fora do player Web, nem todos os pontos dos tópicos 25 e 28.

A regressão de softlock do mesmo teste reduz o inventário a um slot.
A interação real ocupa o único slot com o selo requerido. A chegada
real (quadro 178) aciona a recompensa obrigatória, mas a medalha não
cabe. O WASM registra a chegada e segue simulando, enquanto a missão
permanece ativa e sem recompensa por mais 60 quadros. O adaptador
registra `INV_CAPACITY`, não repete a concessão e só volta a processar
a sessão após reset. Isso é um bloqueio da **missão na fixture de
regressão deliberadamente inválida**, não do jogo Ronda Neon normal.
