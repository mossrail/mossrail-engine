# Gate de design de fase e QA top-down

O gate lê o **project.json nativo** de um jogo top-down v1, transforma sua
matriz de colisão em grade e roda `engine navigation path` para cada
trecho da sequência `spawn → checkpoints ordenados → goal`. Funciona com
matriz em strings/arrays e mapas ASCII externos relativos ao projeto. As
coordenadas do projeto e das regras são em pixels; o relatório usa células
de 16 × 16. Material 0 é livre e qualquer outro material é sólido. O mapa
decorativo (`visual_map`) não participa da prova.

```sh
make
python3 tools/mossrail_level_check.py \
  --workspace . --engine build/engine \
  --project demos/portable/ronda-neon/project.json \
  --rules fixtures/level-check/ronda-neon.json
python3 tests/test_mossrail_level_check.py build/engine
```

O sidecar de regras é opcional. Exemplo:

```json
{
  "version": 1,
  "checkpoints": [{"id": "east-street", "at": [210, 120]}],
  "sight": [{"id": "clear-street", "from": "spawn", "to": "east-street", "expect": "visible"}]
}
```

- `spawn` e `goal` são nomes reservados. Cada checkpoint tem um ID
  próprio e indica um waypoint de QA, não um novo save ou trigger do jogo.
- Uma janela de visão pode exigir `visible` ou `occluded` entre dois
  waypoints; o gate usa a regra de visibilidade de grade de
  `physics/aabb.cpp` e retorna o primeiro tile ou quina dupla que bloqueia.
- O JSON inclui hashes dos inputs e da grade derivada, status por trecho,
  códigos de diagnóstico e caminho de A* (custo em milésimos de tile).
  Caminhos com mais de 48 células têm começo/fim e hash do array inteiro
  em UTF-8, JSON compacto e LF. Os caminhos de entrada são relativos ao
  workspace, sem symlinks/hardlinks ou travessia de diretório.
- Códigos de saída: 0 gate aprovado, 1 gate reprovado (relatório no stdout),
  2 entrada inválida, 4 erro de motor (diagnóstico no stderr).

## Prova e limite

A fixture reutiliza o mapa de Ronda Neon. A rota estática entre os três
trechos tem custos de 10, 14 e 4 tiles, e o armazém bloqueia a visão em
`[5,4]`. A regressão injeta uma parede separadora no projeto nativo,
sem tapar os endpoints: o gate encontra o trecho inacessível e a
visibilidade que se perdeu. O replay nativo de 200 quadros chega
ao objetivo no original e não chega com a parede. A prova de replay
mostra uma rodada real com os inputs do projeto, não a execução dos
checkpoints declarados no gate.

O gate mede conectividade cardinal para **pontos** numa grade estática e
não substitui `engine --validate` ou replay. Não prova que o AABB específico
do personagem cabe, nem dinâmica, alcance da interação, segredos, saves,
rankings, estados de missões ou plataforma de salto. Entradas com plataformas,
colisores autorais adicionais e gêneros/modelos fora do recorte são recusadas;
o verificador não pode ignorá-los e ainda afirmar sucesso. A detecção
avança partes dos tópicos 53 e 64, sem concluir nenhum.

## Modelo de missão e portas (opcional)

O mesmo sidecar v1 pode ter `mission`, sem alterar o projeto nativo:

```json
{
  "version": 1,
  "mission": {
    "facts": ["seal", "trinket"],
    "goal_requires": [],
    "doors": [{"at": [88, 24], "requires": ["seal"]}],
    "actions": [
      {"id": "take-seal", "at": [40, 24], "requires": [], "grant": ["seal"]},
      {"id": "trade-seal", "at": [56, 56], "requires": ["seal"], "consume": ["seal"], "grant": ["trinket"]}
    ]
  }
}
```

- `facts` é o universo booleano (até 12); `initial` lista os fatos
  presentes na largada (opcional, padrão vazio). A porta ocupa uma
  célula livre do mapa nativo e só deixa entrar quando **todos** os seus
  fatos estão presentes. Cada ação declarada é opcional quando o jogador
  está na célula correspondente; pode executar no máximo uma vez e
  consumir fatos explicitamente exigidos ou conceder novos. Ações não
  podem estar em uma célula de porta. `goal_requires` lista os fatos
  requeridos para vencer na célula do objetivo nativo.
- Busca exaustivamente estados `(célula, fatos, ações gastas)`, com
  movimentos cardinais e ações custando 1 passo abstrato. Estados de
  vitória são terminais. A busca reversa marca quais estados ainda
  permitem vencer; arquivos e rede não são alterados.
- `solvable` significa que todos os estados alcançáveis ainda permitem
  vencer. `softlock` indica que existe uma rota vencedora, mas também
  um estado alcançável sem recuperação; o resultado usa a primeira
  testemunha mínima em ordem determinística. `impossible` significa
  que não há rota vencedora desde o spawn, e informa se a célula final
  ou certas portas sequer puderam ser visitadas. Ao atingir 16.384
  estados antes de exaurir o grafo, retorna `inconclusive` e reprova o
  gate sem emitir uma conclusão falsa.
- A rota estática normal de A* continua no relatório, **sem** o
  modelo de portas, para comparar as duas provas. Os witnesses de missão
  usam passos abstratos, não quadros do jogo; caminhos longos conservam
  prefixo, sufixo e SHA-256 do traço completo.

A regressão `python3 tests/test_mossrail_level_mission.py build/engine`
carrega um projeto top-down nativo válido e usa o sidecar de exemplo num
corredor. A rota vencedora leva 7 passos, mas a troca irrevogável do
único selo por um adereço leva a um softlock em 6. Remover a troca ou
adicionar um retorno resolve; retirar a fonte do selo torna a missão
impossível. O teste cobre ainda esgotamento do orçamento e regras inválidas.

Esse modelo não implementa portas no motor e não descobre essas
regras sozinho: só prova o que o autor modelou. Independentemente, o
teste do player Web em [PORTABLE-GAMEPLAY-BRIDGE.md](PORTABLE-GAMEPLAY-BRIDGE.md)
reproduz um bloqueio real de missão por capacidade de inventário.
