# Validação de gameplay por invariantes (§53)

A suíte reúne as propriedades que **este jogo e este roteiro** têm de
respeitar. Ela utiliza telemetria nativa real; não simula uma partida
nova nem modifica a fase ou um save. A análise estática opcional é
separada: indica o que é alcançável no modelo configurado, não o que
um jogador obrigatoriamente fará.

~~~sh
./mossrail --workspace DIR gameplay validate \
  --suite ARQUIVO.json --require-pass
~~~

A suíte JSON usa `schema: "mossrail.gameplay-validation/v1"`.
Os caminhos são relativos ao workspace. O relatório informa os
resultados das verificações e as evidências observadas. Use
`--require-pass` para que falhas nos gates resultem em erro
de saída 3 sem esconder o relatório JSON.

## Planejar uma validação útil

- Faça uma captura nativa com o projeto, entrada, seed e intervalo de
  ticks conhecidos. Inclua os caminhos de sucesso, falha e retorno
  que você deseja provar. Dê a cada regra um nome estável.
- **Espaço:** delimite onde atores e objetos podem existir e quais
  movimentos ou colisões violam o jogo. Um NPC parado em um roteiro
  não prova que ele está travado; a condição deve declarar quando
  o cenário exige movimento.
- **Eventos e progressão:** diga quais objetivos, itens, checkpoints,
  recompensas e resultados precisam ocorrer, em qual ordem e quantas
  vezes. Uma regra de “nunca duplicar”, sem a primeira recompensa
  observada, não prova que a recompensa funciona.
- **Referências e estados:** confronte as relações declaradas e as
  transições que precisam ser visíveis. A presença de uma ID
  não prova coerência narrativa. O gatilho de um softlock pode não
  estar na captura; combine roteiros que forcem as ramificações
  relevantes com análise de estado quando o modelo a representar.
- **Saves:** compare a continuação de referência com uma execução
  restaurada no checkpoint desejado. Registre as mesmas entradas,
  seed e faixa de ticks. Uma equivalência válida vale só para os
  saves e a continuação fornecidos, não para outras versões ou
  formatos de persistência.
- **Níveis:** use a descrição nativa e, quando aplicável, as
  regras de missão do [gate de design de níveis](LEVEL-DESIGN-CHECK.md).
  Colisões, portas e capacidades declaradas no modelo são condições da
  prova. A existência de uma rota não comprova que o personagem
  conseguirá percorrê-la sob todas as regras dinâmicas do jogo.

## Ler os resultados

Uma condição exigida mas não observada não deve passar. Aponte a
testemunha na telemetria, corrija o roteiro ou revise a própria
invariante antes de chamar o caso de validado. Não use um relatório
verde para sustentar que jogo não tem loops, quedas infinitas,
recompensas duplicadas, objetos inacessíveis ou saves corrompidos
fora das situações analisadas. Não há detector universal de gameplay.

## Contrato da suíte

Além de `schema`, declare `project`, `level_rules`, `telemetry` e
`checks` (1 a 64 checagens, até quatro equivalências de save). A
suíte tem até 256 KiB; a telemetria, até 16 MiB e 16.384 quadros,
além do orçamento de registros de eventos, entidades e colisões. `project` recebe o caminho de um projeto
nativo top-down em JSON; use `null` para omitir o gate estático. Nesse caso,
`level_rules` também deve ser `null`. Se o projeto for informado,
`level_rules` pode indicar regras de missão ou ficar `null`.
`telemetry` aponta para a captura nativa v1 contínua. Cada checagem
tem `kind` e `id` e seus campos próprios:

- `spatial`: `entity`, `bounds: [min_x,min_y,max_x,max_y]`,
  `max_stationary_frames`, `fall_velocity_threshold`,
  `max_fall_frames` e, opcionalmente, `max_collisions`. Configure
  os limites em coordenadas e quadros da telemetria.
- `lifecycle`: `minimum_goal_frame`, `terminal` (`victory`,
  `defeat` ou `either`), `defeat_event` (ID ou `null`),
  `progress_events`, `transitions` (`{from,to}`),
  `max_event_repeats` (`{type,max}`) e `max_cycle_repeats`.
  Os limites operam sobre os eventos e sequências escolhidos,
  não sobre todos os possíveis ciclos do jogo.
- `references`: `required_entities: [ID]` exige entidades observadas;
  `narrative: [{entity,event}]` liga referência narrativa a evento da
  entidade; `objects: [{entity,reachable_via_event}]` exige presença
  (`null`) ou evento explícito ligado à entidade (ID do evento). Não confunda presença no mundo com alcance observado.
- `save_equivalence`: `resumed`, `start_frame`, `continuous_ecs`
  e `resumed_ecs`. Use os caminhos das capturas restauradas e as
  duas provas ECS correspondentes ao final do recorte. Compara os quadros
  absolutos consecutivos e os bytes dos dois snapshots ECS.
- `invariant`: `rule` é uma regra de
  [GAMEPLAY-CHECK](GAMEPLAY-CHECK.md), sem ID interno;
  a checagem externa já fornece o `id`.

## Exemplo reproduzível com Ronda Neon

Da raiz do pacote, após construir a engine:

~~~sh
python3 tests/test_mossrail_gameplay_validation_cli.py build/engine
~~~

O teste prepara o workspace temporário a partir de
`fixtures/gameplay-validation/ronda-neon.json`. Ele gera telemetria
pela partida nativa contínua de 200 quadros, salva no meio, restaura
e repete a entrada restante. O teste então chama a CLI real com
`gameplay validate --suite suite.json --require-pass` nesse workspace.
Não aponte a CLI diretamente à fixture no checkout: primeiro são
necessárias as capturas reais e os caminhos relativos do exemplo.
