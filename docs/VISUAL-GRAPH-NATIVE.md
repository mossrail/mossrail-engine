# Observador de grafo visual no runtime nativo

O ponto de entrada nativo integra um grafo tipado v1 a uma execução nova.
O grafo recebe relatórios de gameplay, não um ponteiro para o jogo. Alimenta
estado e sinais independentes; não muda a física, os inputs nem os assets.

```sh
make
build/engine --validate demos/portable/ronda-neon --visual-graph fixtures/visual-script/ronda-neon.json
build/engine --project demos/portable/ronda-neon --input demos/portable/ronda-neon/input.json \
  --frames 200 --headless 1 --ecs 1 --visual-graph fixtures/visual-script/ronda-neon.json \
  --out /tmp/mossrail-ronda-nativa
```

O resultado `visual-graph.json` contém o estado final, último quadro e sinais
recentes, com o mesmo contrato da extensão Web. A opção valida o grafo e os
vínculos de eventos antes de criar a saída. Não sobrescreve um relatório já
existente e é incompatível com persistência nativa nesta versão: checkpoints
antigos não incluem o estado
do grafo. O destino deve pertencer a uma única invocação. Um erro durante um
quadro encerra a execução com diagnóstico; resultados de uma execução que
falhou não devem ser usados como prova. O modo sem a flag continua igual.

Teste: `python3 tests/test_native_visual_graph_integration.py build/engine`.
Compara 200 quadros e ECS byte a byte, executa a extensão Web sobre a telemetria
nativa como oráculo independente, verifica PNG/GIF/WAV e exercita rejeições.
É uma fatia dos tópicos 11, 45 e 46. Não inclui edição nodal, atuação do
grafo na simulação, scripts arbitrários, estado em checkpoint ou depuração
interativa. Veja [o contrato de interpretação](VISUAL-SCRIPT-NATIVE.md).
