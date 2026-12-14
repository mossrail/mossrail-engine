# Física 2D nativa (§20)

A Mossrail tem subsistemas 2D distintos. Use
`build/engine rigid-shape-2d CENA.json` para corpos com formas e
restrições; `build/engine rigid-2d CENA.json` para o caminho de CCD
contínuo com caixas alinhadas aos eixos; e
`build/engine physics-query CONSULTA.json` para consulta espacial.
O controlador de personagens e as plataformas do runtime 2D têm testes
próprios. Não confunda CCD de caixas com garantia de colisão contínua
para qualquer rotação ou polígono composto.

No solver de formas, círculos e caixas preservam o comportamento
anterior. Polígonos convexos informam `shape:{type:"polygon",vertices:[...]}`.
O composto informa `shape:{type:"compound",parts:[...]}`, com círculos,
caixas ou convexos locais; não pode conter outro composto. As partes
podem ter `offset` e rotação locais. Contatos entre compostos usam o
contato de maior profundidade testado; não é uma malha côncava contínua.
O solver usa subpassos e não trata curvas como colisores.

Corpos dinâmicos têm massa positiva, estáticos têm massa zero. Use
`kinematic:true` com massa zero e velocidade prescrita para movimento
sem resposta dinâmica própria. `sensor:true` observa sobreposição
sem aplicar impulso. Use `one_way:true` apenas em uma caixa horizontal
suportada: passagem pela face de baixo e contato quando chega de cima.
Camadas e máscaras continuam filtrando contatos. Forças, impulsos,
fricção e restituição têm efeitos observáveis no estado; as juntas de
distância, mola e corda usam ticks determinísticos. Corda frouxa não
empurra. Os relatórios exportam corpos, pontos de contato, normais,
impulsos e, quando configurados, eventos de sensores.

O diagnóstico local `tools/mossrail_rigid_shape_debug.py` resume dados
do solver e pode mostrar uma visualização técnica, não um sprite ou
novo estilo de jogo. Não altera a cena nem o editor. Testes em CPU/headless
não equivalem a paridade universal de física com outra engine,
simulação de tecido ou CCD de todos os formatos.

Para uma consulta contínua sem aplicar forças, use no `physics-query`
`{"type":"shape_cast","box":[0,4,2,2],"delta":[12000,0]}`.
O resultado é o primeiro impacto com posição do canto da caixa,
fração, normal e ID. Máscara, exclusões e início dentro são os mesmos
filtros do raycast. É um deslocamento AABB, sem rotação.

As fixtures estão em `fixtures/rigid-extensions/`:
`convex-joints.json`, `platforms.json` e `sensors-force.json`. O Y
cresce para baixo. A saída de sensores informa `begin` e `end` e o
tick original. Rode `make test-rigid-extensions` para as extensões e
as principais regressões nativas.
