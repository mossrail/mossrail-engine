# Runtime portátil da Oficina

Uma mesma simulação e renderização C++ (a classe `pixel::Scene`), não uma reimplementação
da lógica em JavaScript. O compilador da Oficina carrega o projeto normalmente e empacota
os valores validados de mapas/sprites/paleta/atores/regras/SFX/trilhas e [colisores autorais](docs/RUNTIME-SCENE-COLLIDERS.md). A saída executa
essa cena em Linux e em WebAssembly. No navegador, JavaScript só entrega comandos,
desenha pixels já calculados, toca o PCM e opera a interface.

```sh
make -j2
python3 tools/build_portable_runtime.py demos/portable/ronda-neon \
  --wasi-cxx /opt/wasi-sdk/bin/clang++ \
  --wasi-sysroot /opt/wasi-sdk/share/wasi-sysroot \
  --out /tmp/ronda-neon-build --title 'Ronda Neon'
```

Dependências: Linux, Python 3, GNU Make, compilador C++20 + zlib para a Oficina
nativa, Clang/LLD com sysroot libc++ para wasm32-wasi. Clang 19 com pacotes Debian
`wasi-libc`, `libc++-19-dev-wasm32`, `libc++abi-19-dev-wasm32`,
`libclang-rt-19-dev-wasm32` é outra configuração (o `--sysroot` é `/usr` nesse caso).
**Nenhum toolchain é empacotado.**

- Abra `index.html` diretamente (offline); teclado, controles por toque, som opcional e reiniciar.
- Acrescente `--native-window` com os cabeçalhos SDL2 para compilar também
  `oficina-player`. É um aplicativo Linux que não usa navegador; precisa da
  biblioteca SDL2 no sistema. Use setas/WASD, Espaço, E, R para reiniciar e Esc para sair.
  `SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy ./oficina-player --smoke 60` verifica
  a inicialização, a fila de eventos e a apresentação de 60 quadros sem um monitor.
- `oficina-replay` é um executável Linux de teste, não um jogador em janela; leia **uma máscara
  de teclas por linha** no stdin (1 esquerda, 2 direita, 4 cima, 8 baixo, 16 pulo,
  32 usar; soma para simultâneas). A saída JSONL tem telemetria e hashes RGBA e PCM.
- `game.json` pode alimentar `tools/export_game.py android-project /tmp/ronda-neon-build
  --manifest /tmp/ronda-neon-build/game.json --out /tmp/ronda-android.zip`.
  O WebView usa exatamente o mesmo HTML e WASM local; o gerador por si só não compila/instala APK.
- `IDENTIDADE.json` precisa ser mantido com o artefato para verificar hashes da compilação.

## Teste ponta a ponta

```sh
CHROMIUM=/path/to/chromium python3 tests/portable_runtime.py \
  --engine build/engine --project demos/portable/ronda-neon \
  --input demos/portable/ronda-neon/input.json --build /tmp/ronda-neon-build
```
Usa Playwright e Pillow. Compara a telemetria, pixels e áudio da CLI antiga com
o replay nativo portátil e com o WASM dentro do Chromium; depois testa teclado
e toque em retrato e paisagem, sem rede. Os hashes de quadro do teste são FNV-1a
para regressão; os de identidade são SHA-256.

## Limites

A exportação abrange o schema 1 de `Project` e a classe `Scene` 2D / CPU.
O snapshot interno **não é** arquivo de edição. Para mudar cena/recursos, regenere.
A prévia HTML pode ser usada para conferência no desktop, mas a ferramenta não
é um editor ao vivo. Não exporta a lógica JS do Trinca para C++, a campanha C++
de jogos que usam `game::Campaign`, 3D, plugins, nem builds iOS/Windows/macOS.
O teste neste módulo não atesta compatibilidade com todo projeto, resultado de
benchmark em celular real ou paridade geral com Godot.

## QA nativa sem renderizar

Use `build/engine --project PROJECT --input INPUT --frames 200 --headless 1 --ecs 1 --out NEW_RUN`
para executar o mesmo loop de gameplay sem render, amostras PCM ou janela. Ele escreve
telemetria e um snapshot opcional do ECS, do último tick ou de um tick escolhido com
`--ecs-frame N`. Esse modo não executa inspeções
de sobreposição/clipping de sprites. Ele é uma ferramenta do CLI nativo, não um modo do
player ou uma funcionalidade de atualização de APK. Veja [ECS](docs/ECS.md) e
[comparação de replays](docs/REPLAY-COMPARE.md).
