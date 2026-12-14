# MossTexture

`python tools/mossrail_creative_texture.py --job fixtures/studio-grade/mosstexture/ronda-material-paint.json --zip > textura.zip` importa a textura de ardósia gerada anteriormente por ImageGen e aplica pintura de superfície no espaço da malha. A projeção triplanar pondera eixos pelas normais; a pintura tem camadas, stencil e filtros por material ou curvatura medida por variação das normais. As ilhas UV são rastreadas, arestas físicas comuns são comparadas nos dois lados, e sobreposições da rasterização são recusadas.

O pacote exporta seis canais: albedo sRGB; rugosidade, metallic, AO e height lineares; normal em espaço de mundo. A cor é filtrada em linear para mips, as normais são renormalizadas, e quatro texels de padding são estendidos antes dos três níveis. A prévia CPU aplica iluminação a triângulos da malha sob perfis quente/frio. Isso não certifica ausência de bleeding para uma cadeia arbitrária de mipmaps ou normal map tangente.

`python tests/acceptance_creative_texture.py` verifica a origem gerada, stencil restrito, oito pares de costura, seis canais nos três níveis e duas iluminações distintas. O caso da costura usa uma pintura que deve ficar contínua em dois recortes da mesma superfície.
