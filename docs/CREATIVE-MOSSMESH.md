# MossMesh: modelagem técnica

`python tools/mossrail_creative_mesh.py --job fixtures/studio-grade/mossmesh/operations.json --zip > malhas.zip` aplica operações declarativas e exporta malhas, métricas e glTF nos casos triangulados. O núcleo de integração passa somente comandos permitidos a um worker BMesh fixo em Blender background, com autoexec desabilitado; não executa scripts trazidos pelo projeto.

Os casos incluem extrude, inset, bevel, bridge, merge limitado por tolerância, dissolve, knife por corda entre âncoras, loop cut propagado em quads, triangulação, Catmull–Clark e snapping. Cada face mantém índices, material e UV por canto. Faces novas cujas UVs colapsaram têm projeção local contabilizada no recibo, que não equivale a um atlas de UV empacotado.

A verificação independente audita incidência de arestas, fans de vértices, orientação, área geométrica e área UV após cada operação. `python tests/acceptance_creative_mesh.py` valida dez casos fechados e um aberto, 24 faces após subdividir o cubo e importação de 12 triângulos pela engine nativa. A ferramenta requer Blender headless em Linux. Nesta etapa não há integração da modelagem BMesh direta no editor 3D visual.
