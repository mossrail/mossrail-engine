# Sequenciador cinemático (§41)

Use o sequenciador para provar uma cutscene offline com uma cena visual
nativa existente. O plano determina câmera, montagem e escolhas; os
eventos são registrados, não executados. O comando não edita o projeto
nem publica o resultado.

## Comece pela Clareira

Da raiz da Mossrail, com a engine nativa compilada:

~~~sh
D=$(mktemp -d)
mkdir -p "$D/fixtures/cinematic" "$D/fixtures/workshop" "$D/demos/scene-visual"
cp fixtures/cinematic/clareira-branches.json "$D/fixtures/cinematic/"
cp fixtures/workshop/bank-loop.wav "$D/fixtures/workshop/"
cp demos/scene-visual/clareira.json "$D/demos/scene-visual/"
printf '%s\n' '{"abertura":"clareira"}' > "$D/escolhas.json"
./mossrail --workspace "$D" --engine "$PWD/build/engine" cinematic render \
  --sequence fixtures/cinematic/clareira-branches.json --choices escolhas.json --out "$D/montagem"
~~~

Troque o valor da escolha `abertura` por `trilha` e use outro
diretório para revisar a alternativa. A opção `--skip` valida e
devolve o traço da rota sem renderizar. Não substitui a validação
de trilhos, áudio e pós-processamento durante o render. Ramos atingidos sem escolha,
escolhas extras ou destinos desconhecidos falham. Preserve os mesmos
bytes nas fontes, escolhas e renderizador para repetir a prova.

## Contrato v1

O objeto exige `schema: "mossrail.cinematic/v1"`, `scene` (caminho
relativo a uma cena visual nativa), `fps` (1–24), `entry` (primeiro
plano) e `shots` (mapa por ID). Cada plano tem:

- `duration_ms`, `source_ms` e `rail`: duração, tempo inicial de
  leitura da cena e 2–16 pontos locais `{at_ms,x,y}`. Comece em 0
  e use tempos estritamente crescentes. A interpolação cúbica é
  limitada aos extremos de cada segmento e usa a câmera nativa.
- `next` (ID ou `null`) e `choices` (mapa escolha → plano). A
  escolha explícita decide um ramo. Ciclos falham mesmo quando
  pertencem a um ramo que não foi selecionado.
- `transition:{in_ms,out_ms}` e
  `post:{exposure_pct,letterbox_px,focus_rect,blur_radius}`. O
  foco fora da região é desfoque 2D, não uma simulação óptica 3D.
- `audio:[{path,offset_ms,gain_pct}]`,
  `subtitles:[{from_ms,to_ms,text,speaker?}]` e
  `events:[{at_ms,name}]`. Use WAV PCM local de 16 bits mono ou
  estéreo, 8–96 kHz. A montagem mistura em mono. Legendas saem
  também em SRT; eventos são marcas, nunca comandos ou scripts.
- `lip_node` é `null` ou identifica um nó de boca existente.
  A escala em Y usa amplitude observada da mistura. Não detecta
  fonemas, cria bocas ou sintetiza voz.

São até 48 quadros, com no máximo 10 segundos no caminho escolhido.
A saída contém PNGs nativos processados, WAV, SRT e o relatório de
escolhas e eventos. Este é um fluxo de montagem offline, não um
tocador instalado no jogo, exportador de vídeo comprimido,
dublador ou editor gráfico de timeline. Nenhuma arte nova é criada.
