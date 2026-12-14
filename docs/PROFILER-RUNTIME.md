# Profiler de runtime (§55)

O profiler registra execução local instrumentada. Use o mesmo projeto,
entrada, quantidade de frames, modo e carga da máquina ao comparar. Um
resultado não é benchmarking universal nem promessa de FPS no telefone.

## Captura nativa

```sh
D=$(mktemp -d)
build/engine --project demos/portable/ronda-neon/project.json \
  --input demos/portable/ronda-neon/input.json --frames 200 --headless 1 --profile 1 --out "$D/rodada"
```

`profile.json` é separado de `telemetry.json`. Sem `--profile 1` não há
coleta nem arquivo adicional. Fases aninhadas têm início/duração em ns por
relógio monotônico; tick −1 significa fora do frame. Tempo do pai inclui
filhos. Não some ambos se a intenção é medir tempo total. As áreas medidas
incluem abrir projeto/inputs, inicializar cena, controles e colisão,
interações, efeitos/câmera, relatórios, serialização e ECS/checkpoint;
offscreen mede também mixagem, rasterização (incluindo desenho de atores
animados), codificação e saída. Uma fase não registrada não vale zero.
A validação de grafo nativo é opcional; não é tempo de build do binário.

## Coletor e comparação

```sh
cp -a demos/portable/ronda-neon "$D/ronda"
./mossrail --workspace "$D/ronda" project migrate --id ronda-profiler --entry project.json
./mossrail --workspace "$D" --engine "$PWD/build/engine" profiler capture \
  --project ronda --input ronda/input.json --frames 200 --mode headless > "$D/baseline.json"
```

Repita o comando com `--baseline baseline.json --max-p95-ns VALOR` ou
`--max-regression-ppm VALOR` para um gate (saída 3 quando falha).
O baseline usa a mesma carga, incluindo prefixo de input, frames, modo e
projeto. A versão do executável está registrada separadamente para
comparação antes/depois. Ruído pequeno pode vir de carga ou frequência.
`--format chrome` exporta timeline; `--format folded` exporta tempo
exclusivo dos escopos para flame graph, não amostra de pilha nem medição
de todos os jobs. O p50/p95 mede duração dos frames, pacing a distância
entre inícios; throughput não é FPS de display.

O wrapper mede CPU de usuário/sistema e pico de RSS informado por Linux
(`wait4`) e amostra RSS/threads de `/proc` em intervalos de 5 ms; a amostra
pode perder picos e o pico de processo pode refletir a criação/exec inicial.
RSS não é VRAM nem alocação de heap por fase. `--gpu` é uma prova separada
de sete consultas GL_TIME_ELAPSED de 64 bits no Mesa OpenGL por software,
com resultado do buffer verificado. Não mede GPU física, draw/timing de
display, VRAM, triângulos/overdraw, GC ou latência de rede/dispositivo.
Métricas indisponíveis permanecem nulas. Offscreen informa ainda
sobreposição observada entre sprites, somada por par: não representa
overdraw de toda a imagem. Para custos de compilação e
produção fora do processo use [captura de métricas](METRICAS-DE-PRODUCAO.md).
