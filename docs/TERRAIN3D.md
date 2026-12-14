# Terreno 3D: campo de altura e maquete nativa

A ferramenta de autoria offline cria, esculpe, consulta e exporta um
campo de altura para a malha de triângulos do visualizador nativo.
O campo usa X/Z para o solo e Y para a elevação. Não depende de modelo,
imagem, conta, GPU, servidor ou licença adicional.

```sh
python3 tools/mossrail_terrain3d.py --root . init \
  --cols 4 --rows 3 --step-x 2 --step-z 1 --out campo.json
python3 tools/mossrail_terrain3d.py --root . sculpt \
  --source campo.json --out colina.json --x 1 --z 1 --radius 1 --mode add --value 2
python3 tools/mossrail_terrain3d.py --root . sample --source colina.json --x 2 --z 1
python3 tools/mossrail_terrain3d.py --root . export --source colina.json --out malha.json
build/engine workshop maquette --in malha.json --out vistas-colina
python3 tests/test_mossrail_terrain3d.py build/engine
```

As rotas são relativas ao projeto. O arquivo de saída deve ter sufixo
`.json`, estar em uma pasta existente e **não existir**. A ferramenta
não sobrescreve fonte, resultado ou caminho de link, e publica
atomicamente só uma saída validada. O relatório
`mossrail.terrain3d/v1` registra hashes, prova de orçamento e, no export,
limites mundiais, centro e fator de escala. Retornos: 0 passou, 2 erro
de entrada/validação/gravação.

## Formato de autoria

```json
{
  "version": 1,
  "step": [2, 1],
  "heights": [[0, 0, 0, 0], [0, 2, 0, 0], [0, 0, 0, 0]],
  "material": ["#2b4d46", "#597b62", "#a7be82"]
}
```

As linhas avançam Z, colunas avançam X, e a amostra (0,0) tem origem X/Z
zero. `step` é o espaçamento físico por eixo, de 0,0625 a 128. A elevação
pode ir de −128 a 128 inclusive. A rampa é de três tons sRGB opacos.
`sculpt` modifica um círculo em **índices de amostra**, não em metros; os
modos `set` e `add` ajustam ou somam a altura. Raio zero só toca a amostra
central. Fora da grade não há amostras, e estourar o limite vertical
cancela a operação inteira.

O export percorre células em ordem de linhas. Cada quadrado vira dois
triângulos com winding para Y positivo, ligados pela diagonal do
canto inicial ao final. `sample` usa as mesmas duas faces (não interpolação
bilinear) e recebe **coordenadas mundiais**. O preview centraliza na caixa
de limites e escala uniformemente a dimensão mais longa a quatro unidades;
o relatório documenta a conversão; as medidas autorais não são alteradas.
São até 256 vértices e 384 triângulos. Não se normaliza separadamente em cada eixo.

A rota nativa testada é `workshop maquette` no Linux, com duas vistas
ortográficas: oblíqua e superior próxima. O teste contrasta terreno plano
e alterado, reproduz o mesmo frame em duas exportações, verifica os limites
da grade, testa faces por uma altura não coplanar e roda o orçamento
máximo no renderizador. PNGs de prova só são produzidos em diretório
temporário e não são arte de entrega.

O campo exportado **não** é um collider, terreno jogável no
`session3d`, navmesh, textura, sistema de LOD ou streaming. O editor 2D
mantém o tilemap separado: essa CLI não edita esse mapa. Um viewport que
consome maquettes pode carregar a mesma malha final, mas isso não
constitui equivalência de física ou renderers.
