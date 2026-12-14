# Inspetor de replay offline

Abra **Ferramentas → Inspetor de replay** no editor principal ou
`tools/replay-inspector.html` no navegador com os arquivos JS/CSS
vizinhos. A página lê arquivos locais selecionados, sem rede e sem
executar o jogo nem código contido no registro.

Escolha replay A e, para comparar, um replay B. Use anterior, próximo,
a linha do tempo, o campo **Ir ao tick** ou a reprodução de 0,25× a 4×.
Reproduzir avança sobre quadros registrados, não simula estados
intermediários. Em registros que começam de um checkpoint, a linha do
tempo conserva o número absoluto de tick. Entre duas faixas separadas,
o campo pula ao próximo tick existente.

## Entradas

- `telemetry.json` nativo v1: FPS, seed, resolução, intervalo e estado
  real por tick. O arquivo não inclui o estado das teclas; abra a
  entrada nativa correspondente (`{events:[{frame,keys}]}`) como
  arquivo adicional. Quadros da entrada são locais ao início da captura.
- Cápsula v1: expande a telemetria JSON em Base64, confere SHA-256 da
  telemetria e da entrada de autor e já associa as teclas. A página não
  comprova a assinatura de autoria nem verifica o binário do hash.
  Necessita WebCrypto para validar os hashes.
- Captura portátil: array real de `OficinaPortable.replay(masks)` ou
  envelope `mossrail.portable-capture/v1`. Cada quadro carrega estado
  nativo e os hashes RGBA/PCM. O array sem metadados assume 60 FPS
  (runtime portátil), deixa seed e entrada como “não registrada” e
  não tenta inferi-las pelo movimento. O envelope pode incluir FPS,
  resolução, seed real e a entrada nativa que acompanhou a captura.

A página limita arquivos principais a 26 MiB, entradas soltas a
512 KiB, 100.000 quadros e dois milhões de valores JSON. Não enumera
arquivos do computador fora daqueles explicitamente abertos.

## Comparação

Os dados são alinhados pelo número absoluto de tick, não pelo índice
nos arquivos. Um tick sem registro em um dos lados é divergente.
O inspetor marca o primeiro tick divergente e destaca no quadro atual
o primeiro caminho afetado e valores A/B. Entidades são comparadas
por ID; eventos, avisos e colisões mantêm a ordem. Entrada e hashes de
imagem/áudio são comparados apenas quando fornecidos nos dois lados;
diferenças e ausências de metadados aparecem à parte. A comparação
usa números JavaScript, sem tolerâncias configuráveis; para política
de precisão decimal use o comparador nativo documentado em
[REPLAY-COMPARE.md](REPLAY-COMPARE.md).

```sh
CHROMIUM=/caminho/chromium node tests/replay_inspector.cjs \
  tools/replay-inspector.html build/engine
# Para também testar uma exportação WebAssembly real já construída:
CHROMIUM=/caminho/chromium node tests/replay_inspector.cjs \
  tools/replay-inspector.html build/engine build-portatil/index.html
```

O gate gera telemetria real e cápsula de Ronda Neon localmente, verifica
seed, comandos, eventos, estado, etapas e velocidades da interface,
primeira divergência no tick 120, recusa de cápsula adulterada, retomada
nativa com primeiro tick absoluto 8 e toque emulado. A prova opcional abre o player WebAssembly real e carrega seu
array emitido no inspetor. Não é suporte a captura de vídeo, crash de
sistema ou teste Android físico; não substitui a execução nativa.
