# MossPixel

`python tools/mossrail_creative_pixel.py --job fixtures/studio-grade/mosspixel/exact-grid.json --zip > pixel.zip` opera no grid inteiro nativo. O pacote inclui RGBA bruto, prévia PNG e diagnóstico por comando. Sem `--zip`, a CLI devolve o relatório estruturado.

São oferecidos lápis por coordenada, remoção de cotovelos isolados para diagonais pixel-perfect, linhas Bresenham, círculos midpoint, polígono por regra par-ímpar, preenchimento contíguo de quatro vizinhos ou global por igualdade RGBA. As primitivas podem espelhar e aplicar wrap antes de recortar pela seleção. Análise de clusters conecta cores RGBA iguais por quatro vizinhos; contorno pode usar quatro ou oito vizinhos. AA seletivo introduz cobertura parcial em pixels transparentes autorizados. O dithering usa Bayer 4×4 ou difusão Floyd–Steinberg no RGB; alfa fica intacto e não há difusão para fora da máscara.

A seleção binária é verificada antes e depois de cada operação, e o relatório fixa os bytes protegidos por SHA-256. `python tests/acceptance_creative_pixel.py` verifica as matrizes analíticas pixel a pixel, incluindo a remoção do degrau em diagonal, e seis pixels explicitamente protegidos. As imagens do teste são diagramas técnicos, não arte para uso em jogos.
