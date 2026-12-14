# Produção nativa na Pixel Engine 1.0.3

O compilador continua sendo GCC/C++20 com GNU Make e zlib. O executável Linux é estático e opera sem servidor gráfico, placa de som ou acesso à rede. Um agente usa os contratos em [agents/PRODUCAO.md](agents/PRODUCAO.md), edita os arquivos declarativos e roda a CLI. Fontes visuais e musicais têm revisão própria.

## Ambiente, luz e leitura de rota

Os dois lugares em `fixtures/workshop` usam a mesma paleta e as mesmas famílias de peças. Na olaria, o telhado baixo protege as jarras e uma entrada é o ponto de encontro. No moinho, a roda avança sobre a margem e há um suporte para redes. A rota serpenteia por outra margem e reserva outra área de respiro. Os cels são texto. O script `tools/workshop_fixture.py` reproduz os arquivos da prova.

```sh
make -j4
./build/engine scene render --in fixtures/workshop/kiln.scene.json --tick 23 --out /tmp/olaria
./build/engine scene render --in fixtures/workshop/mill.scene.json --tick 23 --out /tmp/moinho
```

| Campo do stage | Contrato |
| --- | --- |
| `composition.materials` | Polígonos de mundo com `id`, `role`, `polygons`, `holes` e `occluder` opcional. A ordem define a prioridade dos materiais. As funções aceitas são `ground`, `route`, `water`, `mass`, `landmark` e `prop`. |
| `composition.families` | Catálogo de duas a oito peças por família. O contorno opaco recortado precisa afastar-se de cada outra peça pelo mínimo `minimum_variant_distance`. A comparação ignora cor e deslocamento no canvas. |
| `composition.placements` | `id`, `family`, `at`, `purpose`, `variant` opcional de índice zero, `order`, `sway` e `material`. Sem `variant`, a seed escolhe o ponto de partida e as instâncias percorrem o catálogo. |
| `composition.zones` | `id`, `rect` em `[x,y,w,h]`, `min` e `max` para contar pivôs por zona. Use máximo zero para uma área de respiro. |
| `composition.route` | Polilinha de mundo amostrada a cada pixel visível. `route_contrast` mede contraste de luminância do piso antes da luz em uma seção de até 14 px. A leitura só cobre trechos que cruzam uma borda de material dentro da seção. |
| `composition.lights` | `id`, `purpose`, `at`, `radius`, índice `color`, `strength`, `materials` e `occlude`. Usa o cálculo em luz linear de `scene paint`, com rampa discretizada e mapeada para a paleta do stage. |
| `composition.transitions` | `from`, `to`, `depth` entre um e quatro pixels e índice `color`, aplicados no lado de origem em direção ao material vizinho. |
| `composition.lighting`, `contacts` | Chaves independentes. `shadow_size` controla os raios da sombra, recortada ao piso e derivada da cor que existe sob o ator. Use `contact_shadow` e `shadow_offset` no ator. |
| `material` e `replay.materials` | Atribuem material pelos pixels opacos da camada ou do rig. No replay, o mapa associa IDs das entidades do projeto aos materiais e segue a cobertura real da cena renderizada. A opção replay.contact_shadow usa a AABB do jogador e exige um material para ele. |

A prova `qa-stage-unlit.png` contém a cena antes das fontes de luz. Compare com `qa-stage-lit.png` para verificar o foco e com `qa-stage-materials.png` para localizar invasões. Em `qa-stage-silhouette.png`, água e chão ficam escuros e as massas recebem branco. O mapa de rota marca verde nos pontos sobre materiais caminháveis e vermelho nos bloqueios. `scene.json` registra coordenadas, densidade, cobertura do teste de contraste e revisão das peças. `trace.jsonl` indica por frame os pixels alterados e bloqueados por fonte. O modo replay herda a câmera do gameplay quando a trilha de câmera do stage está vazia.

A classificação de terreno vem dos polígonos do autor. Ela não substitui o teste de colisão da simulação. As máscaras de oclusão são rasterizadas na janela da câmera. Oclusores fora da viewport não projetam sombra de longo alcance na janela. A cena jogável e a cena RGBA de pintura compartilham o cálculo de luz e a rasterização, com orçamentos de cores próprios.

## Personagens e animação

```sh
./build/engine review character --in fixtures/workshop/lino.review.json --out /tmp/lino --json
./build/engine review choices --in fixtures/workshop/direction.review.json --out /tmp/alternativas --json
```

A revisão compara a escala da frente, perfil e costas. Registre marcas de proporção e silhueta antes de detalhar a face. O rig exporta todos os frames nativos e onion skin com início, centro e fim. Declare a janela de apoio e a âncora, mais `support_travel` se a superfície se move. O erro em pixels aparece no frame e coordenadas do defeito. O comando devolve status 1 ao exceder a tolerância e preserva o bundle de revisão. O primeiro fixture mede o apoio durante um gesto. Use também `lino-walk.review.json`, que move o corpo e alterna os dois pés durante 24 frames. O teste negativo move um apoio travado em 12 px e exige que a revisão encontre a derrapagem.

Em `clips.*.parts`, uma chave `squash` de −4 a 4 deforma a altura da peça por amostragem nearest-neighbor, com o pivô fixo. Para sobreposição de membros, mude `order` na chave da peça. Use offsets de raiz e as janelas de contato já disponíveis para peso e antecipação. Partes deformadas por malha usam os respectivos vértices e cels corretivos.

## UI, diálogo e marca

```sh
./build/engine ui preview --in fixtures/workshop/courier.interface.json --view menu --size '[320,180]' --input next --out /tmp/menu.png
./build/engine ui inspect --in fixtures/workshop/courier.interface.json --view dialogue --size '[240,320]' --tokens '{"speaker":"Nina da Oficina da Margem","story":"Oi. Vamos levar as jarras?","visible":9,"clock":8}'
./build/engine ui brand --in fixtures/workshop/brand.json --out /tmp/marca
```

Declare `safe_area` como margens esquerda, topo, direita e base. Um widget com `action` participa da ordem de navegação. A propriedade `states` pode trocar o painel 9-slice em `idle`, `focus`, `hover` e `confirm`. O retorno de `ui inspect` traz `tokens`, `focus_order`, a geometria, as linhas resultantes e a indicação `text_clipped`. Passe os `tokens` ao próximo evento `next`, `previous`, `confirm`, `hover` ou `touch`. Para os dois últimos, passe coordenadas lógicas em `--at`. É o adaptador de entrada que converte a coordenada do dispositivo para a grade. Construa temas com fontes, bordas, composição e espaçamentos deliberados. O exemplo usa três atlas de estado com a mesma área de toque.

O stage aceita `dialogue_ui` com arquivo `interface` e `view`. Nodes de texto ligam `speaker` e `story`. `reveal: true` recebe a contagem visível do stage. Nodes de retrato têm sua região própria e uma lista `frames`. A fala pode pausar, continuar ou completar a revelação usando `controls` na timeline. A normalização cobre acentos compostos do português, inclusive cedilha, e o prefixo preserva as combinações implementadas. Idiomas que exigem segmentação Unicode completa ou shaping precisam de outro módulo tipográfico.

A marca recebe um desenho nativo e um símbolo com 24 pixels de altura, feito para essa leitura. Exporta 1× e 4×, provas monocromáticas em claro e escuro, atlas e uma capa opcional com coordenadas e escala inteira do logo. As provas de UI incluem 320×180, 240×320, 768×1024 e 1024×768. Confira mudança de orientação, foco, nomes longos e contraste final sobre cada ambiente na revisão editorial.

## Áudio, campanha e trailers

```sh
./build/engine game scaffold --in games/lume/campaign.json --out /tmp/primeira-luz --id primeira-luz
./build/engine game inspect --in /tmp/primeira-luz/campaign.json
python3 games/lume/tools/replay.py build/engine /tmp/lume-replay
python3 games/lume/tools/trailers.py build/engine /tmp/lume-trailers
```

Em `audio.zones`, cada camada declara área `at` e `size`, um WAV PCM de 48 kHz, `fade_ms`, `gain` e `seam_samples` para a costura cruzada. Zonas se somam na área comum. O ouvinte é o jogador do replay ou o primeiro ator visível do stage, com fallback para o centro da câmera. Use `duck` para ceder espaço aos sinais causais. A captura preserva stems e métricas de pico. `audio.reduced` reduz música, ambiência e SFX, preservando os sinais de interface. `reduced_motion` retira sway e faíscas dirigidas e fixa o quadro de retratos. A água procedural e os movimentos essenciais continuam.

O scaffold cria uma campanha nativa de um capítulo a partir de um pacote disponível, com o primeiro mapa, seus recursos e um arquivo editável. `rules.attempt_limit` controla falha opcional. `checkpoint` volta ao início do capítulo conservando as memórias. Depois dos créditos, `new_plus` recomeça com memórias preservadas e incrementa o ciclo. O save v2 registra as ações e a revisão da campanha. Saves dos projetos sem o bloco `rules` continuam em v1. A captura de gameplay usa a mesma máquina de estados da sessão. O adaptador Web de Lume coleta comandos, apresenta quadros e gerencia mídia, sem implementar as regras de jogo.

Em uma EDL, `require_gameplay: true` exige pelo menos um plano com ação registrada e quadros distintos. A verificação usa SHA-256 do trace, dos frames e do áudio da captura. O manifesto informa quantos planos satisfazem o requisito. Com FFmpeg disponível, `--mp4` exporta e verifica as duas versões do vídeo. O histórico de ações continua sendo a fonte de evidência, e não uma legenda impressa na edição.

## Ateliê para agentes

Ative `require_choices` no pipeline para exigir três alternativas estruturais antes de etapas de arte, UI ou captura. `review choices` separa as imagens A/B/C da chave de identificação. Registre duas decisões originais por alternativa, autor, origem, licença, fonte e revisor. Se houver ativos comerciais de referência, use máscaras autorizadas como comparação local. Uma forma próxima demais gera um defeito. A similaridade mede a silhueta e serve como triagem com os materiais fornecidos. A autoria e a autorização de uso ainda precisam de revisão editorial.

```sh
./build/engine atelier run --in workshop.atelier.json --out /tmp/atelier-base --json
./build/engine atelier run --in workshop.atelier.json --out /tmp/atelier-revisao --cache /tmp/atelier-base --json
```

A chave inclui o executável, brief, papéis, opções da etapa, arquivos descobertos e dependências no grafo. `inputs` acrescenta dependências indiretas conhecidas que o manifesto não nomeia, como uma tabela indexada pelo jogo. O ateliê compara o inventário de hashes de cada saída antes de reutilizá-la. Etapas de trailer e direção que dependem de caminhos do próprio bundle executam novamente. Uma alteração no WAV invalida a etapa de cena e seus consumidores, preservando o cache de uma UI independente. Confira `verified_execution` e `verified_cache_hit` no manifesto. Os arquivos Markdown orientam o agente e não são executados pela engine.

## Referências aplicadas

- A prática de separar massa, cor local e realce em clusters, descrita por Derek Yu, virou uma pergunta de QA antes do efeito e antes do zoom. O plano que o jogador precisa atravessar deve sobreviver à leitura em luminância. [Pixel Art Basics](https://www.derekyu.com/makegames/pixelart.html)
- Os recortes oficiais de Eastward e Celeste servem para estudar dois problemas diferentes de leitura, o foco local que conta algo sobre o ambiente e a separação entre personagem, rota e obstáculo. As provas originais registram cada um desses elementos em passes próprios. [Eastward](https://store.steampowered.com/app/977880/Eastward/) · [Celeste](https://www.celestegame.com/)
- As ferramentas do Godot documentam uma solução prática para preservar cantos e resolver o layout com âncoras. O fluxo daqui adiciona interação testável e quatro tamanhos de prova aos painéis de borda fixa. [Godot Control](https://docs.godotengine.org/en/stable/classes/class_control.html) · [Godot NinePatchRect](https://docs.godotengine.org/en/stable/classes/class_ninepatchrect.html)
- Compare quadros anterior e seguinte com o recurso de onion skin do Aseprite. Aqui o mesmo princípio é ligado a uma medição em pixels das âncoras que o artista diz estarem apoiadas. [Aseprite Onion Skinning](https://www.aseprite.org/docs/onion-skinning/)
