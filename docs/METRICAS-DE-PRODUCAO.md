# Métricas de produção por tarefa (§73)

`metrics report` agrega eventos locais por tarefa. É leitura, não roda o
jogo, não consulta faturamento e não altera o arquivo. A ferramenta
agrega o que foi informado; não autentica a origem das observações.
Use registros do executor, da API, do build e da revisão para alimentar
a entrada. Não estime tokens a partir de bytes, nem preencha medidas
ausentes com zero.

~~~sh
./mossrail --workspace DIR metrics report --events FILE
~~~

`FILE` é um caminho local relativo ao workspace. O JSON de entrada usa
`schema: "mossrail.metrics-events/v1"` e a lista `events`. Cada evento
tem `task` (ID estável da tarefa), `kind` e `at_ms` inteiro
(milissegundos na mesma linha temporal da tarefa). Cada tipo só traz os
campos previstos. O leitor aceita até 1 MiB, 4.096 eventos e 256 IDs
de tarefa. IDs têm até 64 caracteres ASCII e começam por letra ou
número. O relatório inclui `source_sha256` dos bytes exatos da entrada:

| Tipo | Campos adicionais | O que registrar |
|---|---|---|
| `task_started`, `first_playable`, `implementation_completed` | nenhum | Início, primeira versão jogável confirmada e fim da implementação. Os tempos são calculados a partir do início, não do primeiro evento qualquer. |
| `task_finished` | `success`: booleano | Resultado terminal observado. Não confundir compilar com cumprir os critérios da tarefa. |
| `tokens` | `input`, `output` | Contagens retornadas pelo provedor ou pelo tokenizer efetivamente utilizado, com o mesmo critério entre comparações. |
| `api_call` | `ok`: booleano | Uma chamada observada; uma chamada malsucedida conta também como erro de API. |
| `correction`, `human_intervention` | nenhum | Uma tentativa real de correção ou uma intervenção, sem duplicar a mesma ocorrência. |
| `regression`, `requirement_met`, `bug` | `key` | ID do caso, requisito ou bug confirmado. Use IDs persistentes, não texto de conversa. |
| `visual` | `score_ppm` (0–1.000.000) | Pontuação sob uma rubrica conhecida; 950.000 corresponde a 95% nessa escala, não a uma avaliação universal de arte. |
| `build` | `duration_ms`, `memory_bytes`, `executable_bytes` | Tempo e memória medidos no build e bytes do artefato resultante. Compare o mesmo alvo e registre se era build limpo ou incremental. |
| `runtime` | `frames`, `duration_ms`, `memory_bytes` | Quadros, duração medida e bytes de memória da execução. FPS usa quadro/segundo, não a frequência nominal da simulação. Informe o modo de execução. |
| `cost` | `amount_micros`, `currency` (três letras maiúsculas) | Valor observado em milionésimos da moeda. Uma unidade monetária vale 1.000.000 micros. |

## Exemplo de contrato em uma pasta descartável

Os números a seguir são **dados sintéticos de teste do formato**,
não resultados de um projeto. Em produção, substitua-os por observações
verificadas.

~~~sh
set -eu
lab=$(mktemp -d)
trap 'rm -rf -- "$lab"' EXIT
cat > "$lab/eventos.json" <<'JSON'
{"schema":"mossrail.metrics-events/v1","events":[
  {"task":"demo","kind":"task_started","at_ms":1000},
  {"task":"demo","kind":"first_playable","at_ms":1100},
  {"task":"demo","kind":"implementation_completed","at_ms":1300},
  {"task":"demo","kind":"task_finished","at_ms":1400,"success":true}
]}
JSON
./mossrail --workspace "$lab" metrics report --events eventos.json
~~~

O intervalo até a primeira versão jogável é 100 ms e o de implementação
é 300 ms. Não há evento de tokens, memória ou custo medido no exemplo.
Valores ausentes aparecem como `null` para medidas sem observação;
um contador de ocorrências pode ser zero quando nenhuma ocorrência
daquele tipo foi registrada. Isso não prova ausência de eventos fora
do arquivo. Totais monetários são separados por moeda: não há
conversão cambial, estimativa de tarifa, nem acréscimo de imposto.

O total de build soma as durações registradas. Memória de pico e
tamanho do executável são os maiores valores observados, não somas.
`runtime_fps_milli` usa o total de quadros dividido pelo total de
duração e é expresso em milésimos de quadros por segundo (por exemplo,
`60000` representa 60 FPS). Regressões, requisitos e bugs contam
pares únicos de tarefa e chave; consistência visual agrega as
pontuações registradas, com média inteira em ppm.

## Comparar sem misturar grandezas

Guarde, junto do relatório, a revisão do projeto, configuração de build,
hardware, modo nativo ou headless, resolução, roteiro, número de
repetições e método de medida. Tempo até jogável depende do critério
de “jogável” estabelecido antes do trabalho. FPS headless é vazão
da simulação, não FPS renderizado; não compare os dois como se fossem
a mesma grandeza. A memória é a medida do coletor indicado, não um
valor atribuído à engine inteira. Tokenização, custos, intervenções e
requisitos externos precisam de registros próprios; o relatório não
infere esses dados a partir do tempo ou volume de arquivos.

Esta é uma trilha local de produção, não um benchmark comparativo
com outro motor, nem prova independente de sucesso, consistência
visual ou cobrança.

## Coletar build e execução locais

O coletor separado executa apenas as tarefas fixas documentadas, com
entrada local confiável. Ao contrário de `metrics report`, a coleta de
build executa o Make e pode criar/atualizar os produtos do checkout.
Use a origem e o ambiente sob controle do operador. A execução de
referência roda o binário nativo em modo headless e usa a telemetria
para confirmar o número de quadros. Não use a coleta como sandbox para
projetos ou executáveis não confiáveis.

~~~sh
captures=$(mktemp -d)
trap 'rm -rf -- "$captures"' EXIT
started=$(python3 -c 'import time; print(time.time_ns() // 1000000)')
python3 tools/mossrail_metrics_capture.py build . --task demo > "$captures/build-events.json"
python3 tools/mossrail_metrics_capture.py runtime build/engine demos/portable/ronda-neon \
  --frames 120 --task demo > "$captures/runtime-events.json"
python3 - "$captures" "$started" <<'PYDATA'
import json, sys
from pathlib import Path
folder = Path(sys.argv[1])
events = [{"task": "demo", "kind": "task_started", "at_ms": int(sys.argv[2])}]
for name in ("build-events.json", "runtime-events.json"):
    events.extend(json.loads((folder / name).read_bytes())["events"])
(folder / "eventos.json").write_text(json.dumps({
    "schema": "mossrail.metrics-events/v1", "events": events
}), encoding="utf-8")
PYDATA
./mossrail --workspace "$captures" metrics report --events eventos.json
~~~

Cada captura bem-sucedida gera um envelope com um evento. Para agregar
ambas na mesma tarefa, concatene as listas `events` em um único
envelope, sem somar o cabeçalho nem duplicar observações. Toda tarefa começa com um evento `task_started`; para obter as durações
de marcos, informe também os marcos observados.
O carimbo é Unix epoch em milissegundos; a duração usa o relógio
monotônico, arredondado para cima a partir de 1 ms. A memória coletada
no Linux é `ru_maxrss` de `wait4` convertido em bytes: pico do maior
processo observado, não a soma simultânea de processos nem medida de
cgroup. O FPS headless inclui inicialização e telemetria; não compara
diretamente renderizadores.
