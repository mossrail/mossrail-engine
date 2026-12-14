# Grafos, shaders e materiais (§19)

Mossrail aceita uma receita JSON `mossrail.material-graph/v1`, compila
o grafo e verifica as variantes usando uma GPU por software local (Mesa).
São leituras reais de framebuffer e buffer de compute: não é só código
GLSL gerado, nem uma prova de desempenho de placa gráfica.

```sh
./mossrail material build --recipe fixtures/shader-materials/surface.json \
  --reload fixtures/shader-materials/surface-broken.json \
  --reload fixtures/shader-materials/surface-edit.json
./mossrail material build --recipe fixtures/shader-materials/surface.json \
  --source desktop-fragment
```

## Linguagem do grafo

Cada nó declara `id`, `op`, `args` (IDs anteriores ou posteriores) e, para
constantes, `value`. A ordem do código é inferida por dependências, com
ciclos, referências ausentes e tipos incompatíveis como erros.
`scalar` aceita escalar 0–1, `color` RGBA 0–1, `tint` lê o bloco
Material std140 `vec4 tint`, e `texture` amostra o RGBA8 ligado a `tex`.
`add` combina tipos iguais, `mul` permite multiplicação por escalar,
`mix` combina duas cores e um escalar, e `saturate` limita a faixa.
`pulse` e `checker` recebem duas cores e resolvem função procedural
pela coordenada UV; exigem o ID de biblioteca e sua versão. Nenhum
nó injeta GLSL, caminho de include ou comando do sistema.

`graph.output` precisa ser cor; `instances` lista 1–8 combinações de
tinta e textura. O preview usa alvo diagnóstico de 8×8, com duas amostras
RGBA8 para observar o padrão e confirmar uniform e textura. Esse alvo
não é asset do jogo. O envelope limita a receita a 96 KiB e 64 nós. O
compute opcional usa até 64 palavras unsigned em SSBO e executa a
operação fixa `y=x*scale+bias`; o host confere o resultado inteiro.
Não expõe programação compute arbitrária.

## Dois destinos e recarga

A mesma receita gera GLSL ES 3.00 e GLSL desktop core 4.30 para
vértice/fragmento; compute usa ES 3.10 e core 4.30. Testes executam ambos
os destinos em um host Linux, Mesa llvmpipe headless, com worker limitado.
Isso não atesta WebGL, Metal, Vulkan, HLSL, driver proprietário ou dispositivo.
O parâmetro `--source` exporta o texto do destino/estágio ativo.

A sessão `Session(build)` verifica a revisão por comparação e substituição,
compila e valida todos os destinos e instâncias antes de atualizar o ativo.
Uma receita inválida deixa o último build utilizável; uma edição boa troca
o hash e os resultados. Uma receita idêntica com revisão correta não
recompila. Não é um watcher automático nem substitui o shader do runtime
legado; o processo de preview exporta a versão ativa. Rode
`make test-material-shaders` para validar fonte, pixels, compute e recarga.
