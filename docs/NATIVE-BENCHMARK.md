# Benchmark nativo de regressão · protocolo 1

Parte dos tópicos [73–74](../MOSSRAIL_SPECIFICATION.md): mede execução real e registra evidência verificável para agentes. Não representa comparação com Godot, Unity ou Unreal nem o benchmark de produção de jogos completos.

~~~sh
python3 tools/native_benchmark.py --engine build/engine
python3 tests/native_benchmark.py build/engine
~~~

A [suíte versionada](../fixtures/native-benchmark-v1.json) traz três casos, executados três vezes cada: navegação na Clareira (rota com 12 células, custo 11828), consultas de física (três consultas, hit mais próximo ID 3) e replay headless de 200 ticks de Ronda Neon até seu objetivo. Cada repetição começa em processo novo; captura do replay em diretório temporário novo. O oráculo faz hash de toda a saída JSON canônica, não apenas dos campos resumidos. O hash usa chaves ordenadas, sem espaços, codificação ASCII com escapes JSON e arrays em sua ordem original; números preservam o tipo inteiro/flutuante do JSON. Mudou deliberadamente a saída? Revise o resultado e só então atualize a expectativa da suíte. Não trate uma divergência de ponto flutuante entre plataformas como defeito automaticamente; valide a precisão necessária antes de aceitar o resultado.

A suíte só aceita `version:1`, `repetitions` de 2 a 7 e de 1 a 3 casos distintos, cada qual com `id` registrado e `expected_sha256` minúsculo de 64 caracteres. O catálogo associa trabalhos a comandos e entradas fixos no código. JSON externo nunca fornece caminhos, flags, programas ou scripts. O executável passado em `--engine` e o checkout local precisam ser confiáveis; o runner não é um sandbox.

## Relatório

Uma linha JSON, versão 1. `ok`, `passed_cases` e `native_invocations_succeeded` distinguem aprovação de disponibilidade de medições. Cada caso inclui hashes da saída observada e esperada, `deterministic`, evidência curta (`proof`) e min/mediana/máximo e amostras de tempo de parede em nanossegundos. O tempo inclui lançamento do processo, interpretação do comando e serialização; não é FPS, tempo interno da função nem medição de build. Sem warm-up artificial, afinidade, isolamento de CPU ou garantia de ruído constante; compare a distribuição na mesma máquina e configuração, não números isolados. A checagem determinística usa hashes, não um limite de tempo arbitrário. O limite de 10 segundos por execução é uma proteção operacional; pode exigir outra máquina para o benchmark.

O relatório inclui SHA-256/tamanho do executável, hash da suíte e de cada fixture, SO, versão do kernel/SO, arquitetura e número de CPUs lógicas. O hash de um diretório é o hash do manifesto ordenado de caminhos relativos, hashes e tamanhos de arquivos. Salve o JSON redirecionando stdout quando quiser preservar a evidência. Saída 0 para sucesso, 1 para regressão/falha de caso e 2 para suíte/ambiente inválido. Erros de sintaxe da própria CLI seguem argparse. Códigos incluem `MR_BENCH_REGRESSION`, `MR_BENCH_NONDETERMINISTIC`, `MR_BENCH_ENGINE`, `MR_BENCH_TIMEOUT`, `MR_BENCH_OUTPUT`, `MR_BENCH_SUITE`, `MR_BENCH_CASE`, `MR_BENCH_VERSION`, `MR_BENCH_FILE`, `MR_BENCH_FIXTURE`, `MR_BENCH_IO`, `MR_BENCH_JSON` e `MR_BENCH_LIMIT`.

Requer Python ≥3.8 com POSIX (`resource`, testado no Linux); executável nativo já compilado. Até 8 KiB de definição, 16 MiB de saída por arquivo de processo, 128 MiB por binário/fixture, 256 arquivos por diretório de fixture. Sem rede, sem publicação e sem alterações de projeto. Métricas ainda não cobertas: tokens, custo, chamadas de modelo, intervenções humanas, FPS, memória, compilação, análise visual e comparações de agentes e engines com orçamento e hardware equivalentes.
