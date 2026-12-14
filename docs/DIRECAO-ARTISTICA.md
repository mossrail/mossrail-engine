# Direção artística por perfil (§63)

Um perfil liga uma cena existente, referências locais e presets de
câmera, materiais e cor. A comparação é feita no quadro renderizado,
não no tamanho de uma captura do editor. O comando não gera arte nem
altera as fontes. Use-o para avaliar propostas de direção sob
condições repetíveis, não como prova de qualidade artística por si só.

~~~sh
./mossrail --workspace . art-direction render \
  --profile PERFIL.json --preset ID --out PASTA_NOVA --require-match
~~~

O workspace contém as entradas. A pasta de saída precisa ser nova.
O quadro `frame.png` e o `report.json` são artefatos da revisão,
não uma atualização do projeto original. Com `--require-match`,
uma diferença acima do limite reprova o preset sem publicar os
artefatos na pasta de saída. Sem a flag, o resultado pode ser usado
para inspeção da diferença, não como aprovação automática.

## Estrutura do perfil

O JSON estrito usa `schema: "mossrail.art-direction/v1"` e contém:

| Campo | Conteúdo |
|---|---|
| `scene` | Caminho local da cena 2D nativa. |
| `art_manifest` | Caminho do manifesto de consistência PNG existente, incluindo as regras de arte aplicáveis ao conjunto e seus hashes. |
| `style` | Texto não vazio de direção para revisão: paleta, proporções, densidade e materiais pretendidos. Não é código nem controla diretamente o render. |
| `references` | Lista de referências PNG locais `{path, sha256}`. O hash confirma quais bytes foram escolhidos; não autentica autoria. |
| `presets` | Lista de propostas renderizáveis, com ID, parâmetros e referência de comparação. |

Cada preset declara `id`, `camera: {x,y,width,height}`, `time_ms`,
`node_scales`, `materials`, `grade`, `particles`, `reference` e
`max_diff_ppm`. `reference` é o caminho cadastrado em `references`. Use a câmera nativa e o instante da cena para compor o
quadro e conferir poses ou animações em escala de produção. Alterações
de escala de nó são aplicadas à cópia de render, não ao documento da cena.
`node_scales` é um mapa de ID do nó para `[razão_x, razão_y]`, com
razões em (0, 8], também aplicadas às chaves de movimento. A câmera
usa até 2.048 px por eixo e `time_ms` vai de 0 a 120.000.
`particles: {"mode":"authored-sprite","node":"ID"}` seleciona
um nó com sprite já autorado. `{"mode":"off","node":"ID"}` oculta
esse sprite na cópia; `{"mode":"off"}` não seleciona nó.
Opcionalmente, `authored-sprite` aceita `emitter` com
`count` (1–16), `spread_px` e `rise_px` (0–256),
`life_ms` (100–10.000) e `scale_pct` (5–100).
A prévia instancia o sprite existente com fases determinísticas,
calculadas pelo tempo amostrado. Não é física de partículas de gameplay.

Um material declara `{sprite, role, swatches}`; `swatches` associa
código RGB original ao RGB de substituição (`"#RRGGBB": "#RRGGBB"`).
O papel fornece contexto de direção; não equivale a shader. O tratamento
final `grade` usa `light_rgb`, `light_strength_ppm`,
`saturation_pct` e `contrast_pct`. É pós-processamento RGB na
resolução nativa do quadro; não redimensiona o resultado.
`light_rgb` são três inteiros de 0 a 255, intensidade em ppm, saturação
e contraste de 0 a 200%, com 100% neutro para os dois últimos.

## Ler a comparação

Fixe a referência, a região da câmera, a escala e o instante da
animação antes de comparar. O limite `max_diff_ppm` expressa partes por
milhão de pixels diferentes: 10.000 ppm equivalem a 1% dos pixels.
Um resultado que passa esse limite só confirma a comparação configurada,
não a intenção artística. Uma correção de composição legítima pode
alargar a diferença; nesse caso, revise a referência de modo explícito,
em vez de elevar o limite para esconder a alteração.

As referências e o manifesto documentam integridade e procedência
**declarada**. Compare também silhueta, leitura do plano de ação,
proporções e ritmo em resolução nativa. O preset não substitui revisão
desses aspectos, não cria textura ou arte nova e não comprova
iluminação 3D, shaders GPU ou um pipeline de partículas de gameplay.

## Exemplo com a Clareira

Da raiz do pacote, com a engine nativa já construída, renderize o
baseline e uma alternativa com a arte original:

~~~sh
set -eu
lab=$(mktemp -d)
./mossrail --workspace . art-direction render \
  --profile fixtures/art-direction/clareira.json \
  --preset baseline --out "$lab/base" --require-match
./mossrail --workspace . art-direction render \
  --profile fixtures/art-direction/clareira.json \
  --preset late-light --out "$lab/alternativa"
~~~

O baseline deve corresponder à referência fixada; a alternativa é uma
variação de revisão, não uma substituição aprovada. Compare os dois
`frame.png` e leia a fração de pixels alterados no relatório. O preset
alternativo muda enquadramento, instante, escala da Onça, material e cor;
a diferença total não atribui a contribuição de cada decisão. Para
atribuir mudanças, varie um parâmetro de cada vez.
