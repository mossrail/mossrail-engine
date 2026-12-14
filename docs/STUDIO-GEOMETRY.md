# Modelagem 3D e geometria (SG-82)

```sh
J=fixtures/studio-grade/geometry/courtyard-arch.json
python tools/mossrail_studio_geometry.py --job "$J" --zip >/tmp/mossrail-arch.zip
python tests/acceptance_studio_geometry.py
```

O blockout agrupa módulos de caixa por camada de detalhe. O manifesto
define unidades de origem, pivô, dimensões, colisores AABB opcionais,
orçamento e tamanho do atlas. As checagens ficam em metros; cada face
ganha um chart UV com margem e o relatório separa topologia por índices
(pode abrir nas costuras UV) da topologia posicional. A ferramenta mede
normais, tangentes, densidade de texel e arestas não manifold. O weld
mescla só posições compatíveis com os mesmos UVs e remove faces
colapsadas/duplicadas. Não faz remalhamento arbitrário.

O LOD retira módulos autorais de detalhe, em conjuntos aninhados,
sem mover a geometria mantida. Os níveis 96/84/48 são importados pelo
motor nativo. O bake grava normais de face no espaço do objeto, em
RGBA linear, e marca sobreposição de interiores como falha.
Não transfere normais de malha alta para baixa em tangent space.

Intercâmbio: o importador C++ existente faz glTF 2.0/GLB estático.
Para USDA, o adaptador recebe um arquivo autocontido e limitado:
um Mesh triangulado, sem referências/composição/variantes, com UV de
vértice. Converte escala e eixo para metros/Y-up e passa pelo mesmo
importador nativo. Formatos binários USD/USDC, deformações e materiais USD
não são suportados. Há oito ângulos de maquete nativa para o arco e quatro
para o fixture USDA convertido. A maquete centraliza/normaliza a largura
para inspeção; não é prova de streaming LOD ou colisão física de gameplay.
