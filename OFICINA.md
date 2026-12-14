# Pixel Engine 1.0.3 + Oficina

A [integração com o palco](INTEGRACAO.md) amplia esta base com câmera, eventos, polígonos e som por superfície.

Extensão C++20 de autoria headless. Não substitui os templates legados nem mexe no Trinca de Barro. O pacote contém fonte, testes e duas cenas sintéticas de regressão. Os desenhos dessas cenas servem para provar ferramentas; não representam uma direção de arte aprovada.

## Executar

Dependências locais: G++ com C++20, GNU Make, zlib de desenvolvimento, Python 3; algumas suítes anteriores usam ferramentas de mídia se disponíveis. Sem instalação global, login ou serviço externo. Na raiz:

```sh
make -j4
make test
D=$(mktemp -d)
build/engine workshop inspect --in fixtures/oficina/bridge.json
build/engine workshop replay --in fixtures/oficina/bridge.json \
  --input fixtures/oficina/bridge.replay.json --out "$D/bridge"
build/engine workshop replay --in fixtures/oficina/shelter.json \
  --input fixtures/oficina/shelter.replay.json --out "$D/shelter"
build/engine workshop poses --in fixtures/oficina/bridge.json --out "$D/poses"
printf '%s\n' '{"move":"e","capture":true}' '{"move":"ne","capture":true}' | \
  build/engine workshop session --in fixtures/oficina/bridge.json --out "$D/session"
```

Os diretórios de saída devem ser novos. A sessão headless recebe uma ação por linha JSON, um tick por ação. Use `n/ne/e/se/s/sw/w/nw`, `idle` ou `interact`. O replay repete a entrada por um número fixo de ticks. Não requer um cliente gráfico; não foi conectado ainda ao navegador ou aos templates existentes.

## Planta compartilhada

- Todo retângulo está em pixel nativo; origem superior esquerda, bordas direita e inferior exclusivas. As posições são inteiras e o movimento avança até um pixel por eixo por tick neste modo. Uma diagonal exige espaço também nas duas tentativas ortogonais; ela não é normalizada para velocidade euclidiana.
- `floor` e `water` desenham chão e determinam suporte. Entre eles, o último vence no mesmo pixel/nível. `solid` desenha e bloqueia o corpo, `decor` só desenha, `occluder` desenha por cima sem bloquear. Cada nível tem terreno e pintura próprios. O retângulo do corpo é relativo ao pivô do sprite e todos os pixels desse corpo devem caber no piso atual.
- Um link troca de nível ao entrar em sua área e só se o corpo cabe em ambos os pisos naquele ponto. Links de ida e volta são explícitos. Não deduza que um corrimão oculta e tem colisão: declare separadamente quando necessário.
- Assets de pintura são decals com coordenadas mundiais e não escrevem na física. Camadas opcionais `tile_layers` recortam um atlas PNG local sem reamostragem: `tile` dá as dimensões, `tiles` liga símbolos a origens no atlas, `rows` compõe a camada, ponto deixa vazio e `at` define a origem no mapa. O atlas entra no hash de revisão. Não distribua assets externos junto do código da engine; a mesma camada funciona com o pack privado indicado pelo autor. Podem ficar antes ou depois do avatar no nível respectivo. Os caminhos para assets são relativos à pasta da planta.
- Interações nomeiam um evento, alvo, nível e alcance em distância Manhattan. O ponto deve estar visível a partir do avatar sem sólidos intermediários. Só `interact` emite o evento; a ferramenta não inventa uma ação de gameplay para o evento.
- Este é um primeiro modo de planta. O comando direto ainda usa viewport fixo; use o palco para câmera móvel. Piso contínuo inclinado, plataformas móveis, importador para campanhas existentes e malha de navegação continuam pendentes.

## Desenho e revisão

Pegue a revisão em `asset inspect --in ASSET --json`. `asset patch` recebe essa revisão, o frame, a camada e a região. As operações antigas continuam disponíveis. Novas:
- `replace`: troca `match` por `color` na seleção.
- `curve`: curva quadrática rasterizada com `from`, `control`, `to` e `color`.
- `dither`: matriz Bayer 4×4, `density` de 0 a 16, `color` e `alternate`.
- `edge`: pinta com `color` apenas pixels `match` vizinhos ortogonais de `alternate`, consultando o bitmap anterior da operação.
- `protect`: lista de retângulos subtraídos da seleção e da zona de leitura nas operações que amostram a própria seleção (por exemplo, translação). O restante segue protegido pelos limites da região e máscara. Arquivos originais e camadas RGBA arquivadas ficam intactos. Use versões preservadas como rollback; ainda não há pilha geral de undo multiasset.

Desenhe uma variante em outro arquivo, aponte um decal da cópia da planta para ela e compare:

```sh
build/engine workshop compare --before PLANTA_ANTES.json --in PLANTA_DEPOIS.json \
  --input REPLAY.json --out PASTA_NOVA
```

A comparação roda a mesma entrada nas duas versões e reporta divergências de posição/nível/colisão e pose/âncora por tick. O mapa rosa é diff de pixels do **quadro final**, não de toda a sequência. As duas sequências completas de posições estão no JSONL. Capturas nativas e vistas geométricas são sincronizadas nos ticks capturados. `poses` exporta a folha a 1× e seus pivôs e âncoras. As oito direções mapeiam para cels do asset e são obrigadas a manter o pivô; o desenho de cada direção ainda é um trabalho de autoria.

Um replay pode declarar contatos com `anchor`, `from`, `through`, `target` e `max_error`; o erro é o maior desvio entre x e y no espaço mundial. O apoio se verifica apenas na janela pedida e o resultado técnico não julga peso ou gesto. A lista de oclusão é de **candidatos pelo retângulo** para cels, não calculada para rigs. A PNG mostra o resultado visual em ambos. A saída 2 indica asserção falha com bundle preservado, 1 entrada inválida/erro e 0 sucesso. Um replay sem asserções demonstra execução, não qualidade.

### Rigs no corpo jogável

Opcionalmente declare `player.rig` com caminho `asset` para um rig existente, `palette` de cores opacas, `origin` relativo ao pé e mapas de clipes por direção em `clips` (em movimento) e `idle` (parado). A posição e os contatos reportados vêm da pose sobre o corpo que recebeu a entrada no replay. A captura geométrica mostra ossos, caixas e encaixes do rig ativo. Direções sem clipe continuam usando os cels fornecidos, por isso cabe ao autor manter a mesma identidade e a mesma escala nos dois modos. Posicionar um rig não resolve sozinho o desenho das direções e transições. Os rigs desta edição exigem viewport de até 320×180. A folha `poses` é dos cels; os rigs aparecem no replay e mantêm suas ferramentas de revisão anteriores.

## Gravação de gameplay e som

Para capturar a passagem com documentação de mídia, acrescente `"capture_edl": true` ao replay. A saída emite `scene.json`, frames consecutivos centralizados num canvas de 320×180, trace, áudio 48 kHz e stems verificáveis. A captura é limitada a 480 ticks. O `trailer render` existente aceita o diretório como fonte sem alteração no editor, inclusive com `require_gameplay`. Uma captura parada não passa pelo requisito de ação real, e capturas com asserções falhas não recebem o manifesto de fonte.

Opcionalmente ligue nomes de ações a SFX editáveis via `"cues": {"step":"passo.json","level_change":"subida.json","lantern_checked":"lanterna.json"}`, em caminhos relativos ao replay. Passos nesta prova marcam o primeiro tick e cada oitavo tick de movimento acumulado, não contatos biomecânicos. Interação só toca com evento emitido; mudança de nível só quando ocorre. O timestamp de cada cue usa o mesmo relógio da simulação. O resto dos buses sai silencioso neste modo. O sequenciador musical, as cenas dirigidas e a edição já existentes não foram refeitos.

## Maquete para desenho em oito direções

`engine workshop maquette --in MODELO.json --out PASTA_NOVA` projeta caixas e malhas trianguladas editáveis em vistas ortográficas com escala fixa. O formato recebe `version: 1`, `size` em pixels, `pixels_per_unit`, `light` como vetor 3D, `materials` com rampas escuras/médias/claras, `boxes` (min/max/material), `meshes` (vertices/triangles/material), `anchors` e `views` (id/yaw/pitch em graus). Exige caixa ou malha; triângulos usam índices a partir de zero. Coordenadas cartesianas com Y para cima; yaw 0 olha a partir de +Z. Use [o esquema](schemas/maquette.schema.json). Exporta imagens transparentes por vista, folha a 1× e a 4×, caixas de silhueta, aviso de corte e âncoras com oclusão aproximada. A projeção usa buffer de profundidade e não depende de GPU ou editor. Serve de referência para desenhar e retocar a direção, não gera um personagem acabado, UVs, materiais texturizados ou animação 3D.

## Estado das 13 frentes

| Frente | Nesta entrega |
|---|---|
| Planta | Retângulos e polígonos com máscara partilhada, níveis e oclusão independente. |
| Oficina de desenho | Quatro operações novas, proteção regional, decal editável e A/B em contexto. |
| Revisão de atuação | Oito direções editáveis, sessão, replay, folha de poses e prova de âncora. |
| Direção de arte | Mantida da 1.0.3; não houve ampliação nesta entrega. |
| Cenografia | Retângulos, camadas e decals compartilhados com a planta. Autotile integrado e formas livres pendentes. |
| Modelagem | Folhas direcionais e maquete ortográfica com caixas e malhas trianguladas. UV, skinning e importadores 3D pendentes. |
| Rigs | Rigs existentes podem ser dirigidos pelo corpo e orientar o diagnóstico; biblioteca nova de rig/modelagem ainda pendente. |
| Comportamento | Evento de interação testável por nível, alcance e linha; IA de NPC e árvores não ampliadas. |
| Luz/VFX | Mantidos do stage existente; não ligados ao novo modo nesta entrega. |
| UI | Mantida da 1.0.3; não houve ampliação nesta entrega. |
| Cutscenes/trailer | Captura aceita pela EDL, palco com câmera e fala por evento; editor de cutscene ainda pendente. |
| Áudio | SFX e stems sincronizados a ações e piso da Oficina, com áudio do palco. Música e mix avançado não ampliados. |
| QA | A/B sincronizado, localização da falha e fixtures positivas e negativas. Colaboração/merge avançado pendente. |

Próxima fatia por dependência: usar a planta e replay no stage principal; sincronizar o stage com o corpo e a pose que jogaram; integrar timeline de cutscene e atuação/contatos com pontos de áudio por material. Depois, completar as frentes editoriais e de estúdio restantes. O fonte base enviado permanece intacto.
