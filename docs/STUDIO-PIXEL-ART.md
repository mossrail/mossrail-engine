# Revisão de pixel art em grade nativa (SG-79)

```sh
python tools/mossrail_studio_pixel.py --job fixtures/studio-grade/pixel-ronda-review.json
python tools/mossrail_studio_pixel.py --job fixtures/studio-grade/pixel-ronda-review.json --zip > /tmp/pixel-ronda.zip
python tests/acceptance_studio_pixel.py
```

O trabalho JSON contém os PNGs de um pack local autorizado para revisão,
pinados por SHA-256, a paleta RGB, as coordenadas em grade inteira, os pixels
que podem ser editados e as operações em sequência. A edição entrega PNGs e
relatório JSON, sem gravar nos PNGs originais. Camadas são mescladas pelo
alpha e pelo deslocamento declarado; o onion skin deixa os vizinhos sob o
quadro atual. Recortes usam coordenadas `[x,y,w,h]` sem interpolação. O analisador
mostra um pixel e seus vizinhos agrupados por RGBA idêntico em 4 direções;
RGB oculto ainda conta na comparação exata e na preservação fora da máscara.

A rampa vem de índices explícitos; matiz volta para a cor mais próxima da
paleta, e dither usa uma matriz Bayer ancorada na grade. O contorno afeta
apenas pixels mascarados elegíveis, com modo de borda interna ou externa.
Não se considera troca de paleta uma produção automática de arte inédita.

O atlas usa extrusão de 2 px no exemplo, com cantos, UVs de borda e centros
dos texels. A garantia é de dados/texels para uma amostra bilinear junto às
bordas nas dimensões exportadas; não há validação de mipmap ou GPU física.
As capturas de 14×30 e 56×120 estão em `docs/evidence/studio-79-captures`.
O retouch de prova é deliberadamente contrastado para auditar a máscara,
não uma escolha de direção artística para o jogo. O teste detecta um pixel
fora da paleta, adulteração da grade e de canto no atlas.
