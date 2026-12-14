# Interface declarativa de jogos

```sh
./mossrail game-ui inspect --scene fixtures/game-ui/hud.json
./mossrail game-ui render --scene fixtures/game-ui/hud.json > hud.html
make test-game-ui
```

Ao exportar um jogo C++/WASM pela ferramenta `tools/build_portable_runtime.py`,
passe `--game-ui fixtures/game-ui/hud.json` e, se necessário,
`--ui-workspace DIRETÓRIO`. O mesmo runtime DOM entra no HTML final e teclas
dos seus controles não vão para o movimento do jogador.

O documento `mossrail.game-ui/v1` compila para HTML independente, sem rede,
dependências JavaScript externas ou framework de UI. Integre a superfície
`MossrailGameUI.mount(root, scene, options)` à camada DOM do jogo Web e receba
ações por `action(id,value)`. No HTML pronto o evento `mossrail-action` tem
`detail:{id,value}`, e `mossrail-drop` tem `detail:{from,to}`. Não há
salvamento implícito de estado. CSS interno e JS empacotado são locais; dados
e textos não viram HTML nem código. Imagens PNG do workspace exigem SHA-256.

- Containers, HUD, grid, flex, âncoras e área segura de viewport. Temas por
  tokens e troca de contraste; transições respeitam movimento reduzido.
- Controles nativos com nomes acessíveis, modal com foco contido e restaurado,
  aba com seleção do teclado, tooltip, tabela e lista virtualizada.
- Controle padrão (eixos/direcional, A e B), teclado e toque. O arraste
  emite identificadores para o jogo decidir se aplica o movimento.
- Imagem/ícone com máscara circular, trechos de texto rico e atlas de fonte
  pinado. O modo bitmap conserva o pixel; SDF calcula distância do contorno
  a partir do alfa de cada glifo fornecido, interpolando na escala de saída.
  Não cria ilustrações ou novos glifos. A amostra usa `letras.png` existente.
- UI diegética projeta ponto global via matriz 4×4 column-major no HUD,
  descartando pontos atrás da câmera ou fora do volume visível. Não implementa
  oclusão por malhas; o jogo fornece matriz e oculte conforme a própria cena.
- `inspect()` retorna bounds em CSS px, foco, clipping, DPR, safe areas,
  aba ativa/modal e movimento reduzido. `position(id, point, matrix)` atualiza
  uma projeção. O teste usa Chromium headless: toque e controle emulados,
  safe area CSS injetada, não aparelho/controle físico. A UI é Web/DOM e não
  um backend/widgets nativos do export Linux/Android.
