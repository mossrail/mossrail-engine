# Tiles, alturas e composição (SG-81)

```sh
J=fixtures/studio-grade/tiles/ronda-courtyard.json
python tools/mossrail_studio_tiles.py --job "$J" --zip >/tmp/ronda-courtyard.zip
python tests/acceptance_studio_tiles.py
```

O manifesto combina um atlas-contínuo pinado, uma folha de oito adereços
do ImageGen e uma grade de terreno com dois materiais. A escolha de
bordas considera os quatro vizinhos cardinais; cantos internos consideram
as diagonais com adjacentes do mesmo material. Origem, dimensões e
coordenadas de atores/objetos são compartilhadas. Cada par de amostras
de fronteira é comparado aos pixels correspondentes do atlas original,
não à hipótese de que pixels vizinhos da mesma textura sejam idênticos.

O caminhar usa alturas e portas explícitas; a composição independente
ordena o desenho por camada e posição Y. Em sobreposição, copa, telhado
e grade só podem cobrir o avatar conforme sua regra de altura, sem criar
um sólido. O parallax calcula deslocamento racional em pixels inteiros
(1/3 no exemplo). A capa pode ocultar até todo o avatar conforme a regra
visual; nenhum collider é extraído do alpha.

O teste passa por grade, copa e telhado; tenta a porta fechada, abre e
prossegue, passa por rampa até o tabuleiro da ponte e testa a colisão
ao sair do caminho de terreno submerso. Saída da rampa pela lateral e
desnível sem rampa falham. A altura intermediária é lógica (meia unidade);
não é um solver contínuo de encosta ou física 3D. A tela é um pátio de
prévia com arte da Ronda Neon, sem modificar a cena original do jogo.
