# Qualidade visual de cenas: evidências do renderizador nativo

O gate usa os renderizadores **CPU** disponíveis. Não há suporte a
shaders autorais/GPU neste recorte. O contrato checa amostras
determinísticas e permite exigir a presença dos sprites escolhidos,
sem classificar todo elemento fora da câmera como problema.

```sh
python3 tools/mossrail_scene_visual_quality.py --workspace . --engine build/engine \
  --contract fixtures/visual-quality/ronda-neon.json
python3 tools/mossrail_scene_visual_quality.py --workspace . --engine build/engine \
  --contract fixtures/visual-quality/clareira.json
python3 tests/test_mossrail_scene_visual_quality.py build/engine
```

O JSON v1 usa `schema: mossrail.scene-visual-quality/v1`, `mode`,
`scene` (caminho relativo do JSON), `samples` (1 a 4 amostras) e
`expectations` opcional. As dependências passam pelo leitor
[scene-dependencies](SCENE-DEPENDENCIES.md). O motor roda sobre
cópias temporárias conferidas por hash, sem alterar a cena/autoria;
as imagens temporárias são evidências de rasterização, não nova arte.

- **`runtime`:** projeto nativo JSON e ticks pós-simulação base zero.
  `input` opcional aponta, a partir do workspace, para o replay nativo.
  A validação nativa rejeita rampas, paletas ou frames de material
  inválidos. Sprites/atlases externos ausentes são diagnosticados.
  Cada expectativa pode dar `sample`, `entity`,
  `min_visible_pixels` (1 se omitido), `max_clipped_permille`,
  `max_overlap_permille` e `allow_fog` (falso se omitido).
  Clipping é a razão entre pixels cortados e toda a silhueta; oclusão
  é a razão entre pixels cobertos por outros sprites de atores e a
  silhueta que está dentro da câmera. Os limites são inclusivos e
  comparados por inteiros. O relatório nativo distingue silhueta
  vazia, sprite fora da janela, oclusão e filtro por fog.
- **`studio`:** composição criada para `engine scene paint`. Checa
  texturas PNG externas pelo grafo de dependências e configurações
  de máscaras/materiais pela passagem nativa. Mostra papéis de
  material que o renderizador carregou. Não recebe expectativas
  por sprite: este ponto de entrada não emite cobertura por sprite.
- **`mesa`:** JSON visual de `engine scene-visual render`; amostras
  em milissegundos. Verifica o PNG embutido e a expectativa
  `{sample, entity}` usando a **interseção com a janela** que o
  renderizador informa. A interseção, por si só, não prova opacidade,
  recorte parcial nem ausência de oclusão na Mesa.

O backend marca `shader_support: not_supported`; campos explícitos
como `shader` ou `shader_graph` na cena, seção visual, sprite, camada, mapa ou material
reprovam em vez de fingir compilação. Isso não é lint de GLSL/WGSL
nem capacidade de materiais GPU.

O teste usa Ronda Neon, Clareira e um PNG de papel já existente.
Em cópias temporárias, verifica: textura ausente e falsa, rampa
desconhecida, material duplicado, declaração de shader, ator totalmente
ocluído, silhueta vazia, recorte parcial e sprite fora da câmera da Mesa.
A camada medida no runtime é a de sprites de atores; efeitos, tiles,
HUD, texto, composição pós-render, outras plataformas e estética
não são medidos por este gate. Ele complementa a inspeção visual, não
declara todos os critérios do tópico 54 atendidos.
