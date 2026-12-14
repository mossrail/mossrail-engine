# Booleanas e reparo

`python tools/mossrail_creative_csg.py --job fixtures/studio-grade/mesh-csg/technical-solids.json --zip > geometria.zip` testa sólidos fechados, executa união/interseção/diferença em Blender background com o solver EXACT e valida orientação e topologia dos resultados. Tolerâncias de inspeção, distância de soldagem e limite de lados para buracos são explícitos. Reparos são uma operação separada da booleana. Uma entrada degenerada não é consertada silenciosamente para passar.

O predicado de orientação usa double quando há margem e alta precisão decimal perto do plano. A BVH reduz os candidatos a triângulos não adjacentes; o relatório distingue cruzamento, sobreposição coplanar, contato e faces degeneradas. Não é certificado matemático de todos os casos, não detecta autocruzamento que só envolve triângulos com vértices compartilhados e não equivale a teste volumétrico de contenção.

`python tests/acceptance_creative_csg.py` verifica volumes analíticos, contato coplanar, uma lâmina fina entre volumes quase coincidentes e reparo de uma aresta duplicada mais buraco. O caso de inspeção reduz 120 pares possíveis a 3 candidatos por BVH.
