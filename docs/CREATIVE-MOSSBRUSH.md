# MossBrush

`python tools/mossrail_creative_brush.py --job fixtures/studio-grade/mossbrush/recorded-round.json --zip > brush.zip` reproduz traços gravados e exporta prévia, tiles e relatório. As amostras têm tempo em milissegundos, coordenadas em 1/256 px, pressão 0–1024 e inclinação em dois eixos. O motor interpola ao longo do caminho estabilizado, acumula espaçamento, usa curva de pressão e afila por velocidade. Textura 8×8, rotação, jitter por seed e simetria determinística são presets declarativos.

Cinco modos: pixel, tinta, aquarela de borda suave, mistura local e borracha Porter–Duff. Aquarela e mistura são aproximações de pincel, não simulação física de pigmentos. O desenho de teste é um padrão técnico de replay; não serve de arte inicial de jogo.

O teste em uma tela lógica de 4096×4096 valida repetição byte a byte, mudança ao trocar seed, remoção de alfa, marca simétrica distante e recusa ao atingir o orçamento. O relatório distingue o pico de bytes do backing de tiles (não RSS do processo) e p50/p95/p99 por dab (não latência física da caneta à tela). Execute `python tests/acceptance_creative_brush.py` para repetir.
