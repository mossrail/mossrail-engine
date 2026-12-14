# Oficina: medição de custo por tick
Use esta ferramenta para achar picos de CPU e verificar um orçamento de tempo antes/depois de mudar uma rotina. Para saber se o comportamento realmente se manteve, compare também o replay com `tools/migration_gate.py`: um profiler não prova paridade de regras.

## Rodar no renderizador real
Use Node.js e Python 3. Sem dependências externas.

```sh
node tools/profile-raster.cjs 360 > /tmp/oficina-a.jsonl
node tools/profile-raster.cjs 360 > /tmp/oficina-b.jsonl
python3 tools/perf_budget.py /tmp/oficina-b.jsonl \
  --baseline /tmp/oficina-a.jsonl --warmup 60 --min-samples 300
```

O exemplo percorre 16 deslocamentos cíclicos de um sprite sintético de 48×40, renderiza com `inverseRgba` da Oficina Web e grava 360 medidas. Ele serve para conferir o fluxo, não como benchmark representativo da campanha. Para medir um antes/depois real, mantenha o mesmo conjunto de entradas, arte, ambiente e versão de Node; mude apenas a implementação em teste. Repita o teste mais de uma vez. As duas sequências de ticks devem ser idênticas; isso não garante que o conteúdo de cena/jogabilidade também seja.

Para um orçamento **escolhido para seu projeto**:

```sh
python3 tools/perf_budget.py /tmp/oficina-b.jsonl --baseline /tmp/oficina-a.jsonl \
  --warmup 60 --max-median-ms 2 --max-p95-ms 4 \
  --slow-ms 8 --max-slow-samples 5 --max-p95-regression-pct 20
```

`--min-samples` usa 20 se omitido. O relatório JSON informa mediana, P95 por posto mais próximo, máximo, amostras lentas **estritamente acima** do limite, oito ticks mais caros (empates no menor tick), SHA-256 dos traces e critérios aprovados/reprovados. Com baseline, retorna as diferenças absolutas e percentuais; se a base for zero, o percentual é `null` e um orçamento relativo só passa se o candidato também for zero. O código de saída é 0 se todos os critérios passam (ou só mediu), 1 se algum orçamento falha, 2 se a entrada ou uso da CLI é inválido.

## Instrumentar uma lógica própria
O Node usa o relógio monotônico `process.hrtime.bigint()`. A serialização/saída da amostra ocorre fora da janela, e o índice avança de modo previsível a cada chamada. Exemplo:

```js
const { profileTicks } = require('./tools/perf-sampler.cjs');
const log = profileTicks((entrada, indice) => jogo.tick(entrada, indice), replay);
process.stdout.write(log);
```

Todo produtor nativo, JS ou navegador pode alimentar o analisador via JSONL UTF-8 com as chaves `tick` (inteiro não negativo, estritamente crescente) e `duration_ns` (inteiro seguro não negativo). Não misture métricas diferentes entre traces. Capture só uma fronteira por lote (por exemplo, simulação **ou** render e não ambos), e compare sob a mesma carga/cena. Computação síncrona apenas neste sampler Node: função assíncrona é rejeitada, pois executar sua primeira parte não corresponde ao custo até concluir.

Tempo do tick não é latência do toque à tela, FPS real, nem aprovação em telefone: este teste não mede eventos de UI, compositor, GPU ou I/O fora da fronteira. Evite orçamento relativo estreito se a medida está junto da resolução do relógio. Os testes sintéticos têm limites exatos, a amostra real não impõe um tempo absoluto universal.

`python3 tests/perf_budget.py` valida o relatório, limites, erros de entrada, extensão Node e amostragem real do raster.
