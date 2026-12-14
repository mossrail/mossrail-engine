# Benchmark de agentes da Mossrail

O protocolo fixa nove cargas: plataforma 2D, metroidvania, RPG 3D, FPS
multiplayer, mundo aberto, estratégia, correção sem regressão, polimento
e exportação multiplataforma. Um plano exige o mesmo caso e requisitos
por hash, **agente, modelo, configuração de host e orçamento** para todas
as engines. Não se misturam orçamento máximo e consumo observado.

```sh
./mossrail agent-benchmark cases
./mossrail agent-benchmark plan --scenario estrategia --agent operador --model modelo-rev \
  --wall-ms 120000 --tokens 12000 --api-calls 36 > plano.json
./mossrail agent-benchmark compare --plan plano.json --receipt mossrail.json --receipt godot.json
./mossrail agent-benchmark baseline
python3 tests/acceptance_agent_benchmark.py
```

Os caminhos dos recibos são relativos ao workspace. O comparador não
executa texto recebido. Só calcula deltas de unidades compartilhadas se
há duas execuções concluídas sob a mesma identidade, medidas e dentro
do orçamento. Ausência, falha, token desconhecido e orçamento excedido
não viram zero. Os hashes vinculam conteúdo, mas não provam a origem dos
recibos por si sós. O operador precisa obter e revisar os recibos externos.
O medidor local encadeia hashes, registra chamadas e tempo reais e só
registra tokens se um contador do provedor estiver disponível.

## Baseline reprodutível atual

- O fluxo local Mossrail observa plataforma nativa, regras de
  metroidvania, RPG/FPS Space3D, dois peers em arena local separada,
  regiões carregadas/descarregadas, estratégia e correção de controles
  com replay determinístico. Isso exercita starters, não entrega jogos
  comerciais completos nem um FPS replicado pronto.
- A prova local de polimento/portabilidade usa RGBA de arte já aprovada,
  interface offline, mistura de áudio com eventos observados e replay
  C++/WASM. Não mede qualidade visual humana.
- O comparativo limitado de runtime usa a mesma navegação em Mossrail
  e Godot, com oráculo independente. Tempos incluem início de processo
  e JSON. Não são tempos isolados do algoritmo nem prova de uma engine
  mais rápida ou melhor no geral.
- Não houve rodada equivalente de agente/modelo com parâmetros iguais
  nos quatro motores. Nenhuma métrica de Unity/Unreal foi preenchida.
  O handoff só descreve o executável licenciado e o projeto autorizado
  que o operador precisa preparar. Nenhum resultado foi publicado
  externamente.
