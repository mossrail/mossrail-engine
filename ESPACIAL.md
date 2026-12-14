# Oficina 4: sessão espacial 3D e sprites 2.5D

`engine workshop session3d --in MUNDO.json --out PASTA_NOVA` roda o mesmo protocolo JSONL usado pelo cliente local. Para abrir os controles no navegador, use `python3 tools/oficina_player.py --space --scene MUNDO.json --record PASTA_NOVA`.

O mundo recebe `version:1`, `palette` opaca, `materials` com três índices (sombra, meio-tom e luz), `sky` opcional, `boxes` com id/min/max/material/solid, `player` com at/material e ajustes de tamanho, velocidade, gravidade e salto, e `camera` com projeção perspectiva ou ortográfica, yaw, pitch, distância e fov. Veja o [esquema](schemas/space3d.schema.json) e a fixture sintética em tests/space3d.py para entradas. A área não tem piso implícito: desenhe plataformas como caixas sólidas. Duas projeções usam a mesma simulação em três eixos.

Inputs: `n/ne/e/se/s/sw/w/nw`, `idle`, `jump`, `turn_left` e `turn_right`. O protocolo aceita `jump:true` junto com direção e `turn` em graus por segundo. O jogador tem corpo AABB e simulação de passo fixo com subticks, paredes, chão, teto e gravidade. O renderizador em software recorta a câmera próxima, calcula profundidade e rasteriza em 320×180. O log guarda comandos, posições, contatos e último quadro. Repetir os comandos reproduz o resultado neste build.

## 2.5D com sprites dentro do espaço

A entrada `sprites` aceita até 64 cartazes voltados à câmera, cada um com `file` (PNG no diretório do projeto), `at` em 3D, `size` em unidades de mundo e `pivot` em pixels nativos opcional. O padrão ancora no meio da base. O mesmo formato pode entrar em `player.sprite` omitindo `at`, substituindo somente a aparência, sem afetar collider ou salto. O renderer usa nearest-neighbor e o teste de profundidade da geometria. Um cartaz pode trocar o PNG direto por um asset editável, com `asset` e uma lista `frames`; o ciclo usa `period` e `phase` em ticks e recusa pivôs instáveis. A profundidade de um cartaz é plana, tomada no pivô; não é recorte volumétrico. Alpha abaixo de 128 é transparente; o restante vira opaco na paleta definida. Uma cor não disponível é rejeitada, sem conversão silenciosa.

## Limites desta edição

O modo 3D ainda é um núcleo jogável, não um substituto para toda a pilha 3D do Godot. Só caixas, materiais indexados e sprites voltados à câmera; não há importador glTF, mesh animada, forças contínuas em corpos dinâmicos, áudio 3D, luzes dinâmicas ou export multiplataforma completos. O cliente é só em loopback para autoria/teste. Projeção matemática 2D–8D é outra ferramenta, não simulação espacial acima de 3D. 
