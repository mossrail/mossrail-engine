# Física 2D a partir do grafo de cena
Novos nós podem ter um `collider2d` opcional sem alterar o esquema v1.
Cenas sem esse componente continuam abrindo e renderizando como antes.
A edição é revisável e segue a transação de cena existente.

```json
[
  {"op":"set_collider2d","id":"Onça","collider":{"box":[0,-10,16,25],"layer":1,"mask":1}}
]
```

A caixa é `[x, y, largura, altura]` no espaço local do nó. A dimensão
aceita é de 0,001 a 1.000.000 unidades. `layer` (1 por padrão, não zero)
e `mask` (todos os bits por padrão, aceita zero) são máscaras de 32 bits.
Use `collider:null` para remover o componente. A operação substitui o
componente inteiro; não é uma mesclagem de propriedades. Renomear,
reparentar e remover carregam o componente junto com o nó. O validador
é o motor nativo e recusa caixas finais inválidas antes do commit. No
espaço de cena, o AABB é o envelope das dimensões transformadas pela
hierarquia, não uma forma orientada. Transformações que colapsam a área
e resultados fora dos limites da simulação são recusados.

```sh
./mossrail inspect clareira.json  # copie a revisão em REV
./mossrail scene apply clareira.json --expected-revision "$REV" --ops ops.json --dry-run
./mossrail query clareira.json --has collider2d --fields id,collider2d,collider2d_world
./mossrail scene physics-preview clareira.json --expected-revision "$REV" --probe probe.json
```

`probe.json` traz uma caixa mundial e velocidade x/y, por exemplo
`{"box":[100,177,5,4],"velocity":[600,0],"ticks":12}`. `ticks` é opcional
(30 por padrão, máximo 120), assim como `layer` e `mask`. Velocidades
aceitas são de −10.000 a 10.000 por eixo. O comando roda o solver C++
`rigid-2d`, sem gravidade, a 60 Hz, com CCD nativo, um corpo de teste e
até 63 obstáculos estáticos. A resposta inclui o hash exato da fonte,
posições, velocidade e contatos por tick, com IDs numéricos ligados
aos nós. O probe tem ID 1. Uma saída acima do orçamento é recusada com
`MR_LIMIT`; use menos ticks. `scene.physics_preview` (RPC) e
`scene_physics_preview` (MCP) recebem `probe` diretamente como objeto;
funcionam em sessões somente leitura.

O editor Web valida, preserva e exporta os dados do colisor, inclusive
após alteração de transformações. No inspetor **Colisor estático 2D**,
adicione, remova e ajuste deslocamento, dimensões, camada e máscara; a
caixa mundial é calculada automaticamente. O desfazer/refazer da cena
inclui essas edições. Reimporte o JSON exportado no fluxo
programático; ele não sobrescreve a fonte nem compartilha o diário.
A prévia nativa não executa o jogo inteiro: não consome animações,
sensores, dinâmica de NPCs ou plataformas, nem configurações da campanha.
É um teste de física da pose base de autoria, não paridade de gameplay.

```sh
python3 tests/scene_physics_preview.py build/engine
OFICINA_CHROMIUM=/path/to/chromium python3 tests/scene_physics_preview.py build/engine --browser
node tests/editor_math.cjs build/engine
```

No modo contínuo, [o jogo pode carregar estes mesmos colisores](RUNTIME-SCENE-COLLIDERS.md). O probe continua sendo uma prova isolada, não a própria partida.
