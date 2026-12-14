# Navegação em mundos por blocos (§31)

A CLI 2D nativa continua resolvendo as rotas A* em grades.
A ferramenta 3D usa polígonos convexos autorados em XYZ, agrupados
em blocos. Ela entrega rotas e pontos de passagem, não move
automaticamente um pawn nem substitui a física ou o streaming visual.

```sh
python3 tools/mossrail_navigation_world.py --manifest MUNDO.json \
  --plan PLANO.json --out ROTEIRO.json
```

O manifesto v1 lista IDs, caminhos relativos e hashes SHA-256 de
cada bloco. Só os blocos ativos são abertos e conferidos. Blocos
mantidos reutilizam o snapshot em memória; uma falha de ativação não
autoriza nova geometria. Regiões no mesmo plano compartilham uma
passagem quando têm uma aresta autorada idêntica. Use links fora
da malha para saltos ou ligações entre níveis. Modo, direção e
custo pertencem aos dados, sem troca implícita entre caminhar,
navegar na água, voo e veículo.

O plano inclui blocos ativos iniciais e passos `route`, `flow`,
`locate`, `update` ou `crowd`. A* seleciona a rota conforme custo
de terreno e links; o campo de fluxo usa caminhos mínimos reversos.
Os pontos médios dos portais mantêm a rota na faixa de polígonos
convexos. Uma lacuna de link fora da malha preserva os dois extremos;
não é um trecho que se deva interpolar como caminhada comum.
`locate` projeta o ponto na superfície válida mais próxima dentro do
limite, respeitando o modo e os obstáculos; não atrai um ponto de fora
de um polígono para a sua borda.

Uma atualização de obstáculos troca a máscara sem reconstruir o
grafo de portais. Mudança de blocos ativos refaz a topologia ativa.
O relatório mostra custo, alcançabilidade, passos, células
compartilhadas e regiões escolhidas. O teste de multidão usa reservas
discretas por região: não deixa dois agentes dividirem o destino
ou trocarem de lugar no mesmo tick. Isso não prova colisão dinâmica
contínua de modelos no gameplay.

Nenhum serviço externo, publicação, redesenho do editor ou pacote
de arte faz parte desse fluxo.

Exemplo reproduzível:

```sh
python3 tools/mossrail_navigation_world.py \
  --manifest fixtures/nav-world/world.json --plan fixtures/nav-world/route-plan.json
build/engine navigation path fixtures/navigation/clareira-grid.json
```

A rota autorada de entrada ao telhado anda por portais e usa uma
ligação entre os pisos Y=0 e Y=3. Ela custa 10.000 no modelo; o enlace
de escada custa 7.000 e não simula a animação ou a física da escada.
Os custos de portais usam distância de centro ao ponto médio da aresta
ponderada pelos custos das regiões, em milésimos do modelo. Não são
segundos. As consultas usam modos separados e não simulam flutuação,
altitude livre ou raio de curva de veículo.

`route.smoothed_waypoints` remove somente portais exatamente
colineares na direção da rota. Clipes ou cruzamentos off-mesh mantêm
pontas explícitas. Um passo `update` também pode informar caixas
`obstacles:[{min:[x,y,z],max:[x,y,z]}]`: a interseção com os limites
da região é conservadora, sem cortar a malha. Note a diferença entre
`source_inactive`, modo incompatível e grafo desconectado.
O relatório de topo `graph` descreve o último conjunto ativo.

`make test-world-navigation` exercita a fixture e as regressões;
`python3 tests/navigation.py build/engine --godot` é uma comparação
delimitada de custos e alcançabilidade em grades 2D, não uma medida de
paridade de malha 3D, desempenho ou movimentação.
