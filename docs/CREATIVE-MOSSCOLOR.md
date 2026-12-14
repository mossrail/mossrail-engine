# MossColor: paletas

`python tools/mossrail_creative_color.py --input fixtures/studio-grade/mosscolor/icc-grid.png --palette fixtures/studio-grade/mosscolor/palette.json --zip > paleta.zip` gera PNG indexado, índices e relatório. O índice 0 é transparente, inclusive após reabrir o PNG. Este fluxo indexado aceita alfa binário; use MossCanvas RGBA quando precisar de semitransparência.

O limite total de entradas inclui transparência; as cores protegidas ficam nos primeiros slots opacos. A quantização oferece median cut, k-means com inicialização determinística e octree por profundidade. Lab/OKLab escolhem a cor mais próxima. Rampas interpolam em linear, hue shift é aplicado em HLS aos slots livres, e remapeamentos não podem substituir slots protegidos ou transparência. As cores proibidas são rejeitadas no resultado, inclusive após transformação. O relatório inclui contraste pela razão de luminância sRGB.

O perfil de entrada pode ser sRGB, Display-P3 declarado ou ICC incorporado. ICC usa LittleCMS via Pillow; a conversão matricial P3 → sRGB relata clipping antes de limitar canais; a saída incorpora um perfil sRGB. `python tests/acceptance_creative_color.py` verifica três quantizadores, round-trip de índices e alfa, travas, recusa de cores, ICC e clipping analítico. Distâncias Lab e OKLab têm escalas distintas; não compare seus números diretamente.
