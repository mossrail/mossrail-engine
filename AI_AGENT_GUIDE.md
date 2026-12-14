# Manual para agentes de IA

Para compor cenas jogáveis, revisar alternativas, montar UI e capturar uma campanha, siga [Produção nativa](WORKSHOP.md) e [o protocolo para agentes](agents/PRODUCAO.md).

## Criar e executar uma cena

```sh
engine --new meu_jogo --template platformer
engine --validate meu_jogo --input meu_jogo/input.json
engine --project meu_jogo --frames 120 --input meu_jogo/input.json \
  --out renders --scale 3 --capture 60 --screenshots 30
```

Use `--template topdown-rpg` para um RPG ou `--template roguelike` para uma masmorra. Os scripts gerados demonstram o objetivo de cada projeto e os encontros no caminho. Use 120 quadros para platformer e roguelike e 192 para o RPG. Cada quadro avança exatamente 1/60 s. A simulação repete os resultados para o mesmo binário, arquivos, entradas e semente. Compare arquivos byte a byte ao verificar uma regressão no mesmo ambiente.

- `--frames` aceita de 1 a 3600 quadros. Sem `--input`, todas as teclas ficam soltas.
- `--scale` aceita inteiros de 1 a 4. Use 3 ou 4 para inspeção. Cada pixel lógico é replicado em um bloco quadrado uniforme.
- `--capture` aceita de 1 a 600 quadros e define a janela final do GIF, limitada ao total simulado. Os quadros usam atrasos de 10 e 20 ms para obter a cadência média de 60 FPS. A exibição depende da política de atrasos do visualizador.
- `--screenshots N` exporta quadros de índices 0, N, 2N etc. O valor 0 desativa as imagens intermediárias.
- A CLI retorna 0 no sucesso e 1 em caso de erro. Os diagnósticos de MML incluem canal, linha e token. A validação rejeita campos desconhecidos, referências ausentes, matrizes irregulares, hitboxes ausentes, cores inválidas, notas fora da escala e comandos de salto ou repetição no MML.

## Manifesto e mapas

O projeto usa `project.json` ou `project.toml` na raiz. Também é possível passar o caminho explícito do manifesto. JSON e TOML usam as mesmas chaves. Os caminhos de assets são relativos à raiz. Cada arquivo de texto pode ter até 8 MiB. Gere um template como primeira referência para copiar os campos e a paleta.

| Chave | Conteúdo |
| --- | --- |
| `version` | Obrigatória, valor `1`. |
| `genre` | `platformer`, `topdown-rpg` ou `roguelike`. |
| `seed` | Inteiro de 0 a 4294967295. Valor padrão 1. Controla textura, masmorra, loot, partículas e ruído. |
| `preset` | `sunset` aplica gradação em faixas ao céu, `dungeon_torch` ilumina ao redor do personagem e `cyberpunk_rain` aplica chuva e zonas alternadas de luz. |
| `palette` | 16, 32 ou 64 cores únicas `#RRGGBB`. O manifesto é o local para definir RGB. |
| `background`, `fog`, `ink` | Índices da paleta para fundo, neblina e interface. `background` é obrigatório. |
| `materials` | Lista de 1 a 16 objetos com o índice `base` e o índice opcional `top` para vegetação ou acabamento superior. O primeiro material vale 1 no mapa. |
| `map` | Matriz de inteiros, lista de linhas ASCII ou caminho do arquivo ASCII. `0` é vazio e `1`, `2` etc. são materiais sólidos. |
| `dungeon` | Alternativa a `map` no roguelike, com `columns` de 20 a 128 e `rows` de 11 a 128. Exige pelo menos dois materiais e gera pontos de início, loot e saída. |
| `sprites` | Objeto de nomes associados a caminhos de sprites JSON/TOML ou à definição inline. |
| `player` | Objeto com `sprite`, `at` e `id` opcional. Em dungeon procedural, omita `at`. |
| `actors` | Lista opcional de NPCs com `id` único, `sprite`, `at` e `dialogue` opcional. |
| `layers` | Lista opcional de camadas, desenhadas da primeira à última, atrás do terreno. |
| `platforms` | Lista opcional de plataformas móveis, disponível em `platformer`. |
| `goal` | Pivot-alvo opcional em pixels mundiais. Entrar a até 10 pixels em cada eixo marca a vitória. A masmorra procedural define seu próprio objetivo. |
| `loot`, `loot_at` | Caminho da tabela de loot e lista opcional de células `[x,y]` no mapa manual. A masmorra procedural escolhe as células. |
| `rules`, `sfx`, `music` | Objetos opcionais definidos nas seções abaixo. |

Cada célula ocupa 16×16 pixels. O mapa manual aceita de 1 a 256 células por eixo. Em ASCII, use o mesmo alfabeto indexado das matrizes de sprite, começando por `0`. Para materiais acima de 9, use `A` para 10, `B` para 11 e assim por diante. As linhas têm largura uniforme, sem espaços. Na renderização, o auto-tiler conecta vizinhos de mesmo material e valida cada diagonal pelos dois cardinais adjacentes, produzindo 47 estados. No limite do mapa, a amostragem da vizinhança repete a última célula. Cantos, vegetação de topo e textura são derivados do estado e da coordenada mundial. Colisão de terreno usa a célula inteira.

## Sprites, animação e camadas

```json
{
  "pivot_point": [2, 3],
  "hitbox": [-1, -2, 3, 3],
  "frames": [
    {
      "frame_duration": 8,
      "pixels": ["..A..", ".ABA.", "ABCCA", ".DDD."]
    },
    {
      "frame_duration": 10,
      "pixels": ["..B..", ".ABA.", "ABCCA", ".D.D."]
    }
  ]
}
```

Use o alfabeto `0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz+/`, onde cada caractere indica um índice a partir de zero. `.` é transparente. O pivot tem origem no canto superior esquerdo do frame e deve estar dentro de todos os frames. A hitbox é `[dx,dy,w,h]` relativa ao pivot, com largura e altura positivas. `frame_duration` conta quadros de simulação e a sequência de frames se repete. Dimensões máximas de 128×128. Substitua `"pixels": [...]` por `"ascii": "sprites/pose.txt"` para ler uma matriz de um arquivo.

`at: [x,y]` posiciona o pivot em pixels mundiais. Use `"effect":"sway"` para balanço senoidal por linha ou `"effect":"squash"` para compressão e alongamento. `amplitude` define a intensidade em pixels inteiros, de 0 a 8. No jogador do platformer, o efeito acompanha salto e impacto. Para NPCs e fundos, o efeito é periódico. Os efeitos remapeiam linhas e colunas inteiras e preservam a hitbox de jogo. A renderização sempre usa a grade lógica de 320×180, com posições inteiras e espelhamento pelo eixo X. A API de projeto oferece esses efeitos, com o controle da deformação feito pela engine.

Para uma camada de fundo, defina `sprite`, `at`, `scroll: [0.25,0.1]`, `fog: 0.4` e, se precisar, `repeat_x` e `repeat_y`. A posição subtrai o produto da câmera por `scroll`. `[0,0]` fixa a camada na tela, `[1,1]` ancora na posição mundial e os dois eixos aceitam valores de 0 a 2. `fog` aceita de 0 a 1 e remapeia o sprite ao índice mais próximo da interpolação com a cor atmosférica. A função de iluminação considera luminância e matiz. Sombras buscam tons mais frios e luzes, mais quentes, conforme as cores disponíveis na paleta.

## Regras e entradas

O script registra o conjunto completo de teclas mantidas a partir de cada quadro. Os eventos devem aparecer com índices estritamente crescentes, começando em zero ou depois. Entradas posteriores ao último quadro ainda são validadas. Use uma lista vazia para soltar todas as teclas.

```json
{"events":[
  {"frame":0,"keys":["right"]},
  {"frame":24,"keys":["right","jump"]},
  {"frame":27,"keys":["right"]},
  {"frame":100,"keys":[]}
]}
```

- **Platformer**. `speed` e `jump_speed` usam pixels por quadro, `gravity` usa pixels por quadro ao quadrado e `terminal_velocity` limita a queda. `coyote_frames` permite pular após sair da borda e `buffer_frames` mantém um pedido de pulo até o pouso. `look_ahead` determina o avanço horizontal da câmera em pixels. Uma plataforma usa `{"id":"lift","box":[140,120,27,5],"travel":[28,-20],"period":120,"color":24}`. O movimento vai da posição inicial ao deslocamento e retorna em `period` quadros. Uma plataforma carrega o jogador apoiado, pode empurrá-lo e para no trecho em que ele ficaria prensado.
- **Top-down RPG**. Combine `up`, `down`, `left` e `right` para oito direções, com velocidade diagonal normalizada. Os sprites são ordenados pelo fundo da hitbox. NPCs possuem colisores. Pressione `interact` a até 24 pixels de um NPC visível para abrir o diálogo. A caixa revela um caractere a cada dois quadros. Outro pressionamento revela tudo ou fecha o diálogo se já estiver completo. Use ASCII imprimível, quebras de linha e até 200 caracteres. A fonte embutida desenha letras, dígitos e pontuação básica.
- **Roguelike**. O jogador avança uma célula por novo pressionamento direcional e conta um turno também ao bater em uma parede. Para repetir uma direção, solte a tecla entre os avanços. `interact` sem diálogo pode passar um turno. `fov` define um raio de 1 a 18 células. O raycast bloqueia paredes e impede visibilidade por quinas fechadas. As células visitadas continuam visíveis em penumbra. Num mapa manual, posicione o jogador no centro da célula, em `[16*x+8,16*y+8]`. Forneça caixas de NPCs e jogador contidas em uma célula em torno do pivot. A tabela de loot é um JSON como `[{"id":"ember","weight":6,"color":9},{"id":"jade","weight":3,"color":26}]`. O sorteio usa pesos relativos. Tocar um item o coleta.

A lógica específica de um jogo pode ser integrada aos módulos C++ de cena e física. Os arquivos de projeto definem cenas, ações predefinidas e entradas finitas. O validador recusa comandos arbitrários e laços nas linguagens de dados, e a opção `music.loop` repete um trecho finito somente durante os quadros solicitados.

## Áudio

### SFX

```json
{
  "wave": "square",
  "freq_start": 440,
  "freq_end": 880,
  "attack": 0.005,
  "decay": 0.15,
  "sustain": 0.35,
  "hold": 0.02,
  "release": 0.04,
  "gain": 0.45,
  "duty": 0.25
}
```

As ondas aceitas são `square`, `triangle`, `saw`, `white` e `pink`. As frequências estão em Hz e fazem uma varredura linear nas ondas tonais. As etapas de tempo do envelope estão em segundos e `sustain` é um nível de 0 a 1 mantido por `hold`. `duty` define a largura de pulso da onda quadrada. No manifesto, mapeie o evento para um caminho ou objeto SFX em `sfx`. Os eventos de cena são `jump`, `land`, `step`, `coin`, `interact`, `dialogue_end` e `goal`. Cada template fornece também explosão e laser para exportação independente ou uso em lógica de jogo C++.

```sh
engine --sfx meu_jogo/sfx/laser.json --out laser.wav --seed 17
```

### Tracker MML

`"music":{"tracks":["music/pulse1.mml","music/pulse2.mml","music/bass.mml","music/drums.mml"],"scale":"C major","loop":true}`

A ordem é pulso de 25%, pulso de 50%, baixo triangular e percussão. Os quatro canais começam no mesmo sample. Use o mesmo `t` para sincronizar a pulsação e durações equivalentes se quiser fechar o loop em todos os canais. O período do loop é determinado pelo canal mais longo.

```text
; Tokens separados por espaços
t132 o4 l8 v80
c e g a r8 C5/8 G4/4. r4
```

| Token | Significado |
| --- | --- |
| `t132` | BPM de 30 a 360. O padrão é 120. |
| `o4`, `<`, `>` | Define ou altera a oitava atual, de 0 a 8. |
| `l8`, `v80` | Duração padrão (colcheia) e intensidade de 0 a 100. |
| `C4 D4 E4 G4 R4 A4` | Maiúsculas com oitava explícita. `R4` é pausa de semínima. |
| `c8 eb8 f#4.` | Minúsculas usam a oitava atual, admitem duração e acidentes. `.` multiplica a duração por 1,5. |
| `G4/8` | Oitava e duração explícitas no mesmo token. |

As durações válidas são 1, 2, 4, 8, 16, 32 e 64. Use `chromatic` ou uma tônica com `major`/`minor`, como `F# minor`. O canal de percussão usa as oitavas 0–2 para bumbo, 3 para caixa e 4–8 para chimbal. Cada canal aceita até 600 s de música. A saída de cena mistura os canais e os efeitos em WAV PCM mono de 16 bits a 48 kHz, com 800 amostras por quadro.

## Feedback de execução

| Arquivo | Como usar |
| --- | --- |
| `screenshot.png` | Quadro final em PNG indexado. Verifique silhueta, contraste e alinhamento. |
| `frame_00000.png` etc. | Quadros intermediários, quando solicitados. Compare posições e composição. |
| `animation.gif` | Últimos quadros. Leia `gif_first_frame` para alinhar o GIF e a telemetria. |
| `audio.wav` | Mix com duração de `frame_count / fps` segundos. |
| `telemetry.json` | Versão, resolução lógica, escala, semente, janela do GIF e um registro por quadro. |

Em `frames[i]`, `entities` informa pivot, posição e tamanho da AABB, com velocidade e estado de apoio no jogador. `camera` usa pixels mundiais, `collisions` registra contatos por eixo, pousos, bloqueios e contatos com plataformas. `events` registra ações como `jump`, `coin` (com o item) e `goal`. Roguelikes incluem `turn` e `player_cell`, e diálogos ativos incluem `actor` e `visible_chars`. `warnings` registra pixels opacos de personagens recortados pela câmera e contagem de pixels opacos sobrepostos para cada par de personagens desenhados. Um aviso pode ser esperado quando um NPC sai do enquadramento ou surge por trás de outro. A auditoria usa a grade lógica e os sprites de entidades visíveis no FOV.

Para depurar um pouso, encontre o evento `land`, compare as AABBs e gere PNGs em quadros próximos. Para depurar ritmo, compare o tempo de cada evento (`frame/60`) com o início das notas e efeitos no WAV. Para depurar arte, altere primeiro a paleta e a iluminação, rode o mesmo script e compare os renders em escala inteira.

## Autoria versionada e revisão de mídia

O CLI continua aceitando a sintaxe 1.0. `engine schema --json` lista os subcomandos e aponta para os [esquemas de autoria](schemas/). Nos novos subcomandos, `--json` produz uma resposta na saída padrão e diagnósticos estruturados na saída de erro, com status 1 em falhas. Diagnósticos incluem caminho do arquivo e, quando aplicável, JSON Pointer, ID do asset e tick. Use um diretório de saída novo em cada variação. `asset render` pode reutilizar um bundle completo da mesma revisão.

### Editar uma pose e provar a alteração

```sh
engine asset import --in demos/studio/art/onca-amostra.png \
  --spec demos/studio/art/onca-import.json --out onca.json --json
engine asset inspect --in onca.json --json
```

Copie o SHA-256 de `revision` da resposta para `base_revision` no patch. A região `[x,y,w,h]` é obrigatória. Esta operação modifica dois pixels na pose `idle` e não escreve no PNG de origem:

```json
{"version":1,"base_revision":"SUBSTITUIR_PELO_SHA256",
 "operations":[{"op":"line","frame":"idle","layer":"ink","region":[34,11,3,1],
 "from":[34,11],"to":[36,11],"mask":[".##"],"color":"B"}]}
```

```sh
engine asset patch --in onca.json --patch patch.json --dry-run --json
engine asset patch --in onca.json --patch patch.json --out onca-variante.json
engine asset diff --before onca.json --after onca-variante.json --out comparacao
engine asset render --in onca-variante.json --out poses
engine review report --in onca-variante.json --out revisao
engine review style --in demos/studio/estilo.json --out estilo
```

Cada frame associa camadas a IDs de cel. Cels compartilhados permitem poses vinculadas e edição por cópia, com ID de conteúdo para o novo cel. A ordem de `layers` controla a composição, com visibilidade e máscaras de camada e grupo. A matriz de máscara usa `#` para selecionar e `.` para excluir. A região de um patch restringe o destino. `pencil`, `line`, `polygon` e `fill` pintam; `clear` corta a área selecionada para transparência; `ramp` aplica trocas de índice pela máscara; `compose` carimba um cel; `flip`, `translate` e `rotate90` fazem transformações inteiras dentro da seleção. Uma operação com destino fora da máscara nunca pinta nessa área.

O import aceita PNG RGB, RGBA, escala de cinza ou indexado, conforme as profundidades do esquema, com filtros e Adam7. Frames de um atlas usam retângulos no PNG, pivôs em coordenadas lógicas e o mesmo tamanho lógico. `scale` aceita 1 a 4 e exige replicação uniforme de blocos quando maior que 1. Transparência e RGBA visível são preservados dentro da paleta. `mapping` declara remapeamento explícito por RGBA. Cores desconhecidas retornam as contagens no diagnóstico e podem ser inspecionadas com `--preview` em um diretório. Este modo não publica um documento reutilizável. O atlas transparente exportado inclui padding, eventos, ordem, pivôs, caixas e dimensões. `reimport.json` descreve a imagem composta para reimportação. Guarde o documento original para editar suas camadas separadas.

Em um jogo 1.0, `sprites` também aceita documentos em camadas. O composto precisa caber na paleta do jogo com pixels opacos ou totalmente transparentes. Os pivôs e as hitboxes precisam coincidir entre as poses da versão usada pela física. Em um documento de arte os pivôs, vistas, estados, âncoras e caixas podem variar por frame. Ícones podem definir `safe_region`, estados visuais e `reduced_motion`. Use `asset render --reduced-motion` para exportar a pose estática preferida. As formas das letras dos logos vêm dos cels. `review style` usa o tamanho lógico para montar a família de ícones e prova o atlas e o kerning sem depender apenas de imagens ampliadas.

### Terreno, atores e timeline

Veja os exemplos sob [demos/studio](demos/studio).

- `art_profile` registra altura de referência, gramática de contorno, descrição de formas, direção e densidade. Materiais podem escolher uma rampa de cinco índices para o tom base ou um atlas 16×16. `variants` mapeia IDs Blob de 0 a 46, ou `default`, a frames ponderados. `transitions` escolhe o primeiro vizinho compatível com `target` e `offset`. `tile_overrides` tem precedência e `visual_map` conserva a colisão no `map` original.
- Um rig referencia assets e lista ossos do pai para o filho. Peças têm osso, deslocamento rígido e ordem própria. Para uma variante de rig use `extends` com o nome de um arquivo no mesmo diretório, `part_overrides` por ID e clips substituídos pelo nome. A grade indexada é amostrada uma vez, depois das transformações. `anchors` expõe encaixes e `boxes` registra volumes de colisão, ataque e dano para inspeção.
- Clips têm ticks, loop/once, tracks de ossos e troca de cels. A curva da chave vale até a seguinte. Os tipos são `step`, `linear` ou `ease`. Som e eventos da animação usam IDs estáveis. Por padrão um ID dispara uma vez por execução por ator. `once:false` permite eventos de ciclo, respeitando pausas e o cursor. Contatos usam a cadeia de três nós, limite angular, `target`, sinal de dobra e espaço `world` ou `root`. Priorize `world` para um pé que não pode se mexer enquanto o tronco muda.
- A timeline carrega prefabs inline ou de arquivo, resolução de herança, diálogo, áudio, água e oclusores. Os atores usam estados com blackboard escalar, predicados tipados, prioridade, tempo mínimo, cooldown e ações declarativas `set`. Em caso de empate a ordem de declaração resolve a escolha, começando pelo estado ativo e subindo pelos pais. Use `inputs` ou `event_inputs` para alimentar o agente sem teclado. `trace.jsonl` registra estados, candidatos, entradas, decisão, apoio e eventos.
- A câmera e as chaves locais são trilhas separadas. As camadas declaram scroll, repetição, fog, ordem e sway inteiro. Uma camada à frente pode preservar o ângulo e ocultar parte de um ator. Separe dossel e tronco em assets para deslocar somente as folhas. A água limita reflexos e partículas pela área, máscara, obstáculos e campo vetorial por regiões. Um roteiro alternativo pode apontar para assets autorais independentes.

```sh
engine scene render --in demos/studio/ponte.scene.json --out ponte --json
engine scene render --in demos/studio/ponte.scene.json --tick 71 --debug --out apoio-71
```

`scene render` cria frames PNG com IDs de tick e SHA-256, GIF, áudio, stems, manifesto e telemetria. Uma busca reexecuta desde o tick 0. Exporta a imagem pesquisada e o áudio/trace acumulados até aquele tick, para inspeção de causas. O trailer exige fontes inteiras, começando no tick 0.

### Buses, EDL e verificação

`audio.cues` associa cada som a múltiplas camadas de ondas ou WAV PCM de 16 bits a 48 kHz. WAV estéreo é convertido em mono pela média dos canais. As camadas têm ganho, filtro opcional `lowpass` ou `highpass` com Hz explícitos, e destino em `music`, `ambience`, `sfx` ou `voice_ui`. `mix` automatiza os ganhos por tick; `duck` reduz um bus pelo nível de outro com ataque e recuperação. `mix.json` registra picos pré-clamp, amostras cortadas e camadas descartadas. Replays de projetos antigos preservam o mix 1.0 no bus de música. Para separar esse material em stems use as trilhas de áudio da timeline.

`trailer render` lê um EDL textual v1. Cada plano aponta para um bundle completo `scene.json` com hashes verificáveis, um intervalo de ticks `[in,out)`, crops lógicos `wide` e `vertical`, legenda, título curto, ganho e automação. A edição é a 60/1 FPS e 800 amostras de áudio por tick. O dissolve é uma passagem a partir do último quadro anterior, com o mesmo comprimento do trecho entrante. O bundle exporta sequências 640×360 e 360×640, master WAV, stems, SRT/VTT, storyboard e relatório com origem, gancho e verificação técnica por corte. As legendas saem em arquivos externos e aparecem dentro das margens do vídeo. Use `vertical_fit` para preservar um tabuleiro ou HUD inteiro dentro de uma área segura do plano vertical. O status de composição permanece pendente de revisão visual.

```sh
python3 tests/production.py build/engine /tmp/evidencia
# O comando de exportação usado pelo runner
engine trailer render --in /tmp/evidencia/arco.edl.json --out /tmp/ensemble --mp4 --json
```

O adaptador opcional executa `ffmpeg` com `libx264` e AAC e verifica dimensão, duração e número de quadros com `ffprobe`. Master e versão de menor bitrate informam o tamanho em bytes. Quando o encoder ou o verificador faltam, o manifesto marca o MP4 como indisponível e a sequência e os WAVs continuam acessíveis. O build não liga o FFmpeg ao executável. A distribuição licenciada do encoder depende de como o FFmpeg do ambiente foi compilado. Veja as [notas de licenciamento](README.md#licenciamento).
