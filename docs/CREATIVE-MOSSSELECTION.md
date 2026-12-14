# Seleções e transformações

`python tools/mossrail_creative_selection.py --input fixtures/studio-grade/mossselection/technical-grid.png --job fixtures/studio-grade/mossselection/masked-edit.json --zip > selecao.zip` exporta a imagem e as duas máscaras. **Seleção** autoriza amostras de origem; **máscara de escrita** autoriza destinos. Cobertura 0 não muda aquele pixel, inclusive RGB oculto; uma cobertura intermediária mistura alfa corretamente em representação premultiplicada.

A seleção aceita retângulo, elipse, laço, varinha contígua, cor global e canal. União/interseção/subtração/XOR operam em máscaras suaves. Feather gaussiano, expansão e erosão usam apoio transparente além do canvas. Os mapeamentos inversos são rotação/escala, homografia, malha de triângulos e liquify local de queda suave. Filtros incluem nearest, bilinear, bicúbico, Lanczos e um sampler de vizinhança pixel-aware. O sampler pixel-aware é local e não equivale à preservação perfeita de pixel art sob rotação arbitrária.

`python tests/acceptance_creative_selection.py` verifica os cinco filtros, uma ida e volta de 90° exata em nearest, cobertura suave, perspectiva, warp e liquify. Nove pixels protegidos continuam byte a byte idênticos. A prova de reversibilidade vale para o caso ortogonal sem recorte e não para transformações aproximadas ou com perda.
