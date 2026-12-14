# Partículas e efeitos visuais (§35)

```sh
./mossrail vfx preset smoke > meu-efeito.json
./mossrail vfx run --graph fixtures/vfx-graph/impact.json --gpu
./mossrail arena run --scenario fixtures/arena-combat/orchard.json \
  --format feedback-track > eventos.json
./mossrail vfx run --graph fixtures/vfx-graph/impact.json --track eventos.json
```

O contrato `mossrail.vfx-graph/v1` descreve até 16 emissores, 240 ticks e
128 partículas vivas. As posições e forças são inteiras XYZ. Defina seed,
câmera, alcance de LOD, orçamento e caixas estáticas. A emissão aceita ponto,
volume de caixa e faces da caixa. Faces são selecionadas uniformemente,
não ponderadas pela área. Há disparo único, periódico, por evento do
replay/arena ou sub-emissão por morte/colisão. Subgrafos cíclicos não são
aceitos. Uma partícula aparece com idade zero no tick em que nasce e
começa a integrar forças no tick seguinte.

Velocidade inicial, espalhamento, gravidade/aceleração, vento e turbulência
alimentam o passo. A colisão varre o segmento expandido pelo raio, mantém o
primeiro impacto e reflete a velocidade no eixo da normal segundo o
coeficiente de restituição em ppm. Sobreposição inicial para a partícula
com diagnóstico, sem inventar uma posição de saída. O orçamento limita
as partículas efetivamente vivas; `dropped` acusa falta de capacidade.
Além da distância de LOD, o emissor reduz sua população pela metade e
conta o corte em `culled`.

O preset exportável fornece parâmetros iniciais separados para fogo,
fumaça, água, poeira, magia, impacto e clima. O preview por partícula tem
quadro de flipbook, escala interpolada, intensidade de luz/densidade,
histórico de centros e pares de vértices reais de fita. São dados para
um consumidor, não arte, textura, iluminação renderizada ou volume físico.
`--gpu` faz um segundo cálculo em Mesa por software, lê um SSBO e compara
passos reais sem colisão com o CPU; o restante do grafo continua CPU,
sem prometer renderer GPU ou teste em placa física.

`make test-particle-vfx` verifica colisão varrida, sub-emissão,
eventos observados da arena e igualdade CPU↔Mesa. A fixture usa uma faixa de
teste numérica; não gera mídia nem troca efeitos de jogos existentes.
