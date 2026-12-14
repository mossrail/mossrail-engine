# Jogos e cenas de demonstração

A arte sob `studio/art/` é original desta entrega. A Harpia, a onça, a Lua do Impossível, a marca ARCO e os cenários são amostras, sem alegação de autoria ou aprovação do Trinca de Barro. A lista de movimentos do tabuleiro é uma fixture de uma regra explicitamente provisória. Os exemplos rodam sem editor, publicados apenas como arquivos de desenvolvimento.

| Demo | Ação e condição de teste |
| --- | --- |
| **Farol das Brumas** | Platformer com pedras de atlas e personagem autoral. Corra, salte sobre o vão e alcance a bandeira. A captura registra dois saltos e chegada. |
| **Posto da Mata** | RPG noturno. Abra o diálogo em português, avance pelo beco e chegue ao marco. O script de entrada conclui a cena em 192 ticks. |
| **Trinca de Barro · piloto** | Tabuleiro de 3×3 com movimentos em JSON. A rota demonstra dois empates, uma ficha, três impactos e resultado. O placar pertence à regra, que continua a mesma se o golpe for reeditado. |
| **Ponte das Raízes** | Plano dirigido da ave freando, plantando as garras e fechando a asa. Anote o evento de contato, as travas de humano e onça, a oclusão e a espuma na água. |
| **Coração da Mata** | Plano dirigido de folhas com pivô, árvore e letreiro customizado. |

```sh
make
build/engine scene render --in demos/studio/farol.scene.json --out /tmp/farol
build/engine scene render --in demos/studio/posto.scene.json --out /tmp/posto
build/engine scene render --in demos/studio/trinca-piloto.scene.json --out /tmp/trinca
build/engine scene render --in demos/studio/ponte.scene.json --tick 71 --debug --out /tmp/ponte-71
build/engine review style --in demos/studio/estilo.json --out /tmp/estilo
```

Para editar a partida do Farol ou do Posto, copie a pasta `*-game` e edite `input.json` conforme o manual. Para o tabuleiro, você pode trocar as células `0..8` e os ticks em `board.moves`. O piloto alterna os jogadores, rejeita jogadas em células ocupadas, concede uma ficha a cada dois empates e aplica dano 3 na trinca ou 4 com a ficha consumida na jogada vencedora. A fixture começa com 9 de vida por lado. Esses números são decisões desta amostra.

Os roteiros do trailer ficam em `studio/arco.edl.json`. Para reproduzir o pacote de evidência, o script de teste renderiza as fontes com os mesmos nomes referenciados pelo EDL e passa esses bundles ao exportador:

```sh
python3 tests/production.py build/engine /tmp/arco-evidencias
python3 tests/production.py build/engine /tmp/arco-video --mp4
```

Os desenhos e a fonte de bitmap podem ser regenerados com `python3 demos/make_art.py` (Pillow). `python3 demos/define_games.py build/engine` recria os manifestos e os fixtures de direção. Use as versões JSON incluídas para editar a partir de uma base revisável.
