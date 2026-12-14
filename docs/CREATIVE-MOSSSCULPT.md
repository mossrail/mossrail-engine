# MossSculpt

`python tools/mossrail_creative_sculpt.py --job fixtures/studio-grade/mosssculpt/dense-sculpt.json --zip > escultura.zip` roda pincéis locais numa malha triangulada. Draw, clay, smooth, inflate, crease, grab, flatten e pinch usam influência radial, máscara por vértice, simetria e árvore espacial cKDTree. Cada gesto guarda apenas índices e posições tocados para desfazer/refazer; os modos são aproximações geométricas.

O nível mais fino preserva IDs existentes e propaga proteção aos pontos médios. O refinamento dinâmico racha arestas autorizadas e atualiza as faces incidentes. Remesh voxel global substitui topologia e é negado em uma malha com máscara ativa. O experimento `voxel_copy` opera em cópia separada, explicitamente desmascarada, sem alterar a escultura original.

`python tests/acceptance_creative_sculpt.py` valida 14.912 triângulos, 3.393 vértices protegidos, 32 splits dinâmicos, undo/redo, simetria e remesh fechado. Relata memória das estruturas, RSS do processo Python e latência por gesto, não o RSS do Blender nem latência do dispositivo de entrada.
