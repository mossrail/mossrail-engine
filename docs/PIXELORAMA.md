# Pixelorama na Mossrail

O gerador fornece a arte original; o Pixelorama serve de editor/exportador.
A engine não depende dele para rodar. O fluxo foi verificado com o
[Pixelorama 1.2.4 oficial](https://github.com/Orama-Interactive/Pixelorama/releases/tag/v1.2.4)
no Linux, sem login ou instalação global.

Abra o projeto editável .pxo no Pixelorama desktop. Use o
[export de spritesheet](https://pixelorama.org/user_manual/cli/) em
PNG e JSON, todos os quadros, escala 1× e camadas não separadas.

```sh
Pixelorama.x86_64 --headless --quit -- --export --spritesheet --json --output /pasta/folha.png /pasta/arte.pxo
```

Na Mossrail, use um job local contendo nomes relativos e pins opcionais:

```json
{"png":"folha.png","metadata":"folha.png.json","id":"viajante"}
```

```sh
./mossrail pixelorama import --plan pixelorama-import.json > atlas.json
```

Sem metadata, importa-se um PNG estático. Com o manifesto, a saída informa
dimensões, retângulos, duração e hash RGBA de cada quadro; a chave atlas
contém sprites ou sheets pronta para render2d. A CLI não executa scripts
nem tenta ler .pxo. Split layers, export de seleção, redimensionamento ou
perfis incompatíveis são recusados.

O conversor opcional tools/mossrail_pixelorama_editable.py cria um .pxo
de uma camada a partir de PNG usando um executável local confiável,
reabre a saída no Pixelorama e compara o RGBA. Os arquivos da Ronda Neon
foram mantidos separados do demo de regressão: originais do gerador,
PNGs preparados, exportações e .pxo editáveis. O jogo usa a grade e a
paleta nativas e mantém os mesmos colisores, mapa e controles. A igualdade
RGBA é entre os arquivos preparados e os exportados, não entre a
imagem inteira gerada e a paleta limitada do jogo.
