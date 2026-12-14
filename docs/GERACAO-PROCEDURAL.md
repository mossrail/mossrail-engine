# Geração procedural reproduzível (§33)

A geração recebe um plano declarativo, usa uma seed e devolve um mundo
com medições, conteúdo planejado e uma cena técnica. Ela não modifica
o plano original nem gera arte nova. Uma grade técnica que passa nos
gates pode servir de ponto de partida para uma fase; não é prova de
que as missões, recompensas e encontros já funcionam no jogo.

~~~sh
./mossrail --workspace DIR procedural generate --plan PLANO.json --require-pass
~~~

`--require-pass` retorna código 3 quando um gate falha e mantém
o relatório. O caminho do plano é relativo ao workspace. O objeto JSON estrito usa
`schema: "mossrail.procedural-world/v1"` e os campos
`width`, `height`, `seed`, `tile_px`, `algorithm`, `options`,
`walkable`, `ecology`, `spawn`, `goal`, `minimum_walkable` e
`maximum_walkable`. Fixe a seed, o plano e a revisão da engine
para repetir o resultado. `spawn` e `goal` marcam pontos na grade ou recebem `null`
para escolha automática;
os limites de área caminhável são contagens inclusivas de células e restrições do mundo, não metas que
o gerador possa relaxar até passar.

## Escolher o algoritmo

| Algoritmo | Campos de `options` | Uso |
|---|---|---|
| `perlin`, `simplex` | `scale` | Campos numéricos de elevação e textura de 0 a 1.000. A projeção de colisão é separada: na elevação, valores abaixo de 700 são caminháveis; materiais e biomas são classificações, não texturas PNG. |
| `voronoi` | `sites` | Regiões em torno de pontos gerados pela seed. |
| `cellular` | `fill_ppm`, `steps` | Preenchimento inicial e iterações do autômato celular. |
| `bsp` | `depth` | Particionamento espacial por profundidade. |
| `wfc` | `tiles`, `adjacency: [{from,to}]`, `fixed: [{at,tile}]` | Domínios de tiles, pares permitidos e células fixadas. |

Os intervalos de material no campo de elevação são beira d’água
(<300), solo (300–549), grama (550–699) e pedra (700–1.000).
O WFC tem orçamento de 32 milhões de operações e 8.192 ramificações;
restrição impossível ou orçamento esgotado não relaxa pares de tiles.

Para WFC, declare em `walkable` quais símbolos representam passagem.
Nos demais algoritmos use `["."]`. O relatório separa os dados
gerados da grade normalizada de colisão. Biomas, vegetação, encontros, loot e missões são resultados
do modelo de dados e das regras de ecologia. Em `ecology`, use
`vegetation_count`, `encounter_count`, `loot_count`, `quest_count`
(0 a 32) e `grammar: {axiom,rules,iterations}`. As colocações ocupam
células distintas da maior região caminhável. As arestas de missão
ligam um encontro a um loot, com pares distintos; não são scripts.
A gramática L-system reescreve símbolos, com até oito iterações e
uma saída limitada. A sequência pode orientar a produção posterior,
mas não é um modelo de planta renderizado. Uma missão declarada não executa
scripts, e uma criatura posicionada não ganha IA de gameplay.

## Regenerar uma área

~~~sh
./mossrail --workspace DIR procedural generate --plan PLANO.json \
  --region X Y W H --variant OUTRA_SEED --require-pass
~~~

O retângulo é expresso em células. A variante tem outra seed e o
relatório verifica que as células de fora foram preservadas. As
restrições e as adjacências são avaliadas sobre o resultado **inteiro**,
incluindo as bordas da região e o acesso aos pontos de ecologia
fixados na geração inicial. Não trate um erro como convite para
afrouxar regras automaticamente: reduza a região, revise os limites
ou escolha uma variante conscientemente, preservando o plano
e a tentativa para comparação.

## Revisar o resultado

A cena técnica no relatório pode ser escrita em um arquivo JSON
separado e aberta com `build/engine scene-visual render`. Compare
circulação, conexão, distribuição e transições antes de produzir arte.
O renderer nativo aceita a cena do blockout; ele não transforma
elevação em uma malha de terreno, classifica clima real ou executa as
missões descritas pelo relatório. Valide depois no runtime jogável.

## Exemplo reproduzível com BSP

Da raiz do pacote, com a engine compilada:

~~~sh
set -eu
lab=$(mktemp -d)
./mossrail --workspace . procedural generate \
  --plan fixtures/procedural/lab.json --require-pass > "$lab/mundo.json"
python3 - "$lab" <<'PY'
import json, sys
from pathlib import Path
root = Path(sys.argv[1])
report = json.loads((root / "mundo.json").read_bytes())
(root / "cena.json").write_text(json.dumps(report["scene"]), encoding="utf-8")
PY
build/engine scene-visual render "$lab/cena.json" --out "$lab/render" --time-ms 0
printf 'Relatório e quadro técnico: %s\n' "$lab"
~~~

A fixture usa BSP em 32 × 24 células, seed 4189 e profundidade 2.
O relatório é a prova da geração; o quadro nativo comprova que a
representação técnica é consumível, não que o mundo tenha sido jogado.

As âncoras de entrada e saída do mapa original permanecem fixas numa
regeneração seletiva, inclusive quando calculadas automaticamente.
