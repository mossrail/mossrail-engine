# Blockout e revisão de fases (§64)

O blockout monta uma fase 2D em grade: encaixe módulos, marque pontos
de interesse e revise circulação, visibilidade e percurso antes de
investir em arte. O desenho é técnico; a análise não altera os dados
originais nem implanta mecânicas no jogo.

~~~sh
./mossrail --workspace DIR level blockout --spec BLOCO.json --require-pass
~~~

A saída JSON inclui a grade e uma cena técnica no campo `scene`.
O campo pode ser exportado como JSON para o renderer nativo
`scene-visual render`, sem criar sprites ou texturas. A flag
`--require-pass` mantém o relatório em stdout e retorna código 3
quando os gates não passam.

## Dados estruturados

O arquivo é JSON estrito com `schema: "mossrail.level-blockout/v1"`,
`title` e os campos abaixo. Pontos usam coordenadas inteiras de célula,
com origem em cima à esquerda; `tile_px` controla a representação
em pixels do percurso, não o alcance de uma ação. A cena de prévia
usa até 16 pixels por célula para caber na câmera.

| Campo | Estrutura |
|---|---|
| `grid` | `{width,height,tile_px,modules,placements}`. Cada módulo tem `{id,rows}` com `.` (livre) e `#` (sólido); uma colocação indica `{module,x,y}`. Reuse IDs do catálogo para repetir trechos do layout. |
| `features` | `spawn:[x,y]`; `goals:[{id,at}]`; `volumes:[{id,kind,rect}]`; `portals:[{id,from,to}]`; `actors:[{id,kind,at}]`. |
| `clearance` | Tamanho da pegada quadrada, de 1 a 3 células, ancorada no canto superior esquerdo. |
| `sight` | Lista de `{id,from,to,visible}` com a visibilidade esperada. |
| `actions` | Roteiro explícito, com movimentos como `right`, uso de portal `portal:ID` e `respawn`. Não é um agente autônomo nem um replay do runtime de jogo. |

Células sem módulo ficam sólidas. O compositor rejeita sobreposição
e colocação fora da grade.

O retângulo de volume é `[x,y,w,h]` em células. Tipos:
`trigger`, `safe`, `encounter`, `secret`, `checkpoint`.
Atores `enemy` e `resource` são marcas no layout, não NPCs
autônomos ou um sistema de coleta do jogo. O portal liga dois pontos
declarados; teste cada direção necessária no roteiro.

## Interpretar o relatório

A busca em largura nas quatro direções e pelos portais dirigidos verifica rotas estáticas, considerando a
pegada, e fornece um mapa de distâncias para revisar gargalos e espaço
de circulação. Distância em pixels exclui saltos de portal; o mapa
de calor conta passos, inclusive a transição. A distribuição resume
totais e contagens de atores por volume. Alcance estático não comprova que um jogador passará por
uma fase com física, timing ou inimigos. A checagem de visibilidade
compara a linha de visão de cada par à expectativa declarada; não
substitui oclusão visual por sprite, câmera ou IA sensorial.

Os gates verificam acesso estático a todos os objetivos, as expectativas
de visibilidade e, quando há ações, os objetivos alcançados pelo roteiro.
O replay registra os eventos do blockout. Triggers, zonas, checkpoints
e respawn descritos nele não são automaticamente registrados no runtime.

Para testar uma fase jogável existente use o
[gate de design de nível](LEVEL-DESIGN-CHECK.md) e o replay nativo do projeto.
A imagem técnica ajuda a discutir posição, legibilidade e fluxo;
não substitui teste de gameplay, arte final ou sessões com jogadores.

## Exemplo: dois pátios com portal e checkpoint

Execute da raiz do pacote após construir a engine nativa:

~~~sh
set -eu
lab=$(mktemp -d)
./mossrail --workspace . level blockout \
  --spec fixtures/level-blockout/courtyard.json --require-pass > "$lab/blockout.json"
python3 - "$lab" <<'PY'
import json, sys
from pathlib import Path
lab = Path(sys.argv[1])
report = json.loads((lab / "blockout.json").read_bytes())
(lab / "cena.json").write_text(json.dumps(report["scene"]), encoding="utf-8")
PY
build/engine scene-visual render "$lab/cena.json" --out "$lab/render" --time-ms 0
printf 'Relatório e quadro técnico: %s\n' "$lab"
~~~

O exercício reutiliza módulos de pátio, separados por uma faixa sólida,
e testa o portal dirigido, a linha de visão e um percurso com checkpoint
e respawn. O quadro nativo comprova a leitura da cena técnica; os
eventos e a passagem pelos objetivos vêm da simulação matricial do
relatório, não do renderer.
