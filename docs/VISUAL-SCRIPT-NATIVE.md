# Grafo declarativo no loop nativo (v1)

Implementação C++ de [grafo v1](VISUAL-SCRIPT.md) com a mesma semântica
de controle, tipos e estado da [versão Web](VISUAL-SCRIPT-WEB.md). Use
o grafo de objetivo da Ronda Neon como prova, não como implementação
completa de scripting.

```sh
make -j2
build/engine --project demos/portable/ronda-neon --frames 200 --headless 1 \
  --input demos/portable/ronda-neon/input.json \
  --visual-graph fixtures/visual-script/ronda-neon.json \
  --out /tmp/ronda-grafo-nativo
cat /tmp/ronda-grafo-nativo/visual-graph.json
```

`game/visual_graph.hpp` expõe a biblioteca nativa:

- `load(path)` compila JSON estrito de até 256 KiB, com chaves únicas e
  profundidade limitada. `Graph(Json)` compila um objeto já decodificado.
  O compilador confere os tipos, referências, alcançabilidade, caminhos de
  parada e limites de grafo. Ciclos condicionais não são proibidos, mas a
  execução sempre respeita o orçamento; não há avaliação de código.
- `Graph::run(inputs, state, maxSteps, traceLimit)` executa dados de forma
  isolada e retorna estado, sinais tipados, passos e trace limitado.
  Estouros de inteiro são rejeitados sem wrap; comparação não aproxima
  texto Unicode nem converte números em bool. Não se lê/escreve em disco
  durante a execução; a sequência e o ponto do erro são reproduzíveis.
- `Session::observeFrame(Scene::report(tick))` consome cada tick
  consecutivo, desde 0. Eventos não declarados são ignorados, e as
  declarações devem usar as assinaturas nativas aprovadas:
  `interact(frame:Int, actor:Text)`, `coin(frame:Int, item:Text)`,
  `goal(frame:Int)`, `dialogue_end(frame:Int)` e `step(frame:Int)`.
  Estado e sinais são aplicados juntos no sucesso de um quadro; erro deixa
  o grafo como estava antes daquele quadro. Isto não desfaz estado do ECS
  nativo nem deve ser usado para prometer rollback geral.
- `Session::inspect()` devolve JSON das variáveis, último tick, total
  de sinais e os 32 sinais mais recentes; `reset()` limpa a sessão.
  A sessão não grava checkpoint da engine. O grafo define um objetivo
  adicional construído a partir dos eventos de jogo. Não altera
  entidades, física ou regras originais nesse recorte.

## Provas reproduzíveis

```sh
g++ -std=c++20 -O2 -I. -isystem third_party \
  game/visual_graph.cpp tests/visual_graph_driver.cpp -o /tmp/visual-graph-driver
python3 tests/test_visual_graph_native.py /tmp/visual-graph-driver --engine build/engine
```

A suíte compara resultado e trace com Python, inclusive erro de orçamento
e inteiro excedido. Exercita esquema errado, chaves repetidas, arquivo
grande, ciclos, tipos, referências e atomicidade de sessão após falha.
O teste do motor real compara 200 quadros de telemetria autoral da mesma
partida com e sem o adaptador, e exige uma única conclusão de objetivo
no quadro **178** com **9** eventos de passos; é o mesmo resultado do
adaptador Web no replay demonstrado.

O suporte cobre dados e lógica de gameplay no loop com opção de CLI.
Não há API de edição de nós, subsistema gráfico, grafos com
hot reload, funções/subgrafos, persistência do grafo, ligação reversa
ao ECS, animação, shaders e VFX. O player WASM existente continua usando
o interpretador JS para esse grafo; a biblioteca C++ não foi introduzida
no binário WASM por esta alteração. Não se encerram os tópicos 45 ou 46.
