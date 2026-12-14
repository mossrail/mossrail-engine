# Retopologia e LODs

`python tools/mossrail_creative_retopology.py --job fixtures/studio-grade/retopology/guided-ellipsoid.json --zip > lod.zip` gera dois LODs e um refinamento projetado para inspeção. Colapsos QEM minimizam custo ao longo da aresta, recusam inversões e mantêm bordas, costura declarada e loop-guia. Interpolam UVs e pesos de dois ossos; a lista de vértices do guia é remapeada por LOD. O refinamento local divide arestas longas, relaxa no plano tangente e projeta posição e atributos de volta à superfície.

O teste `python tests/acceptance_creative_retopology.py` verifica desvios geométricos, IoU de silhueta em três eixos, qualidade de triângulos e erro de deslocamento numa pose com pesos. O erro de projeção é amostrado em vértices e avalia candidatos próximos por centróide, não uma distância global de Hausdorff. O refinamento é um passo local em direção a arestas mais regulares, não garante malha quad uniforme.
