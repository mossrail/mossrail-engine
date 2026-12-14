# Analytics local de playtest · protocolo 1

Implementa uma parte do [tópico 67](../MOSSRAIL_SPECIFICATION.md): resumo offline de sessões gravadas, conclusão, tempo observado, contagem de eventos selecionados e comparação descritiva de coortes. Não captura dados de jogadores por padrão, não envia dados a serviços externos e não altera as gravações.

## Uso

Grave cada tentativa em um diretório separado com o executável nativo, como no [comparador de replays](REPLAY-COMPARE.md). Passe apenas registros que você está autorizado a analisar.

~~~sh
python3 tools/playtest_metrics.py --ack-consent --event goal --event jump a1/telemetry.json a2/telemetry.json a3/telemetry.json
python3 tools/playtest_metrics.py --ack-consent --variant b1/telemetry.json --variant b2/telemetry.json --variant b3/telemetry.json a1/telemetry.json a2/telemetry.json a3/telemetry.json
python3 tests/playtest_metrics.py build/engine
~~~

O sinalizador `--ack-consent` é obrigatório, impede leitura sem confirmação e representa a declaração do operador. Não é um gerenciador de consentimento. O programa só abre os caminhos indicados, não procura outras sessões, não cria banco de dados e não registra caminhos, nomes de jogadores, posições, seeds ou payload de eventos em sua saída. Disponibilize o relatório apenas a pessoas autorizadas; o filtro de tamanho não garante anonimato e coortes sobrepostas ou consultas repetidas podem permitir inferências.

## Medidas e privacidade

- Uma entrada equivale a uma gravação de sessão, não a uma pessoa única. Forneça o mesmo cenário e início de captura para os dois grupos quando a comparação precisar refletir diferença de jogo. O programa não emparelha usuários, não randomiza, não valida desenho experimental e não calcula significância/causalidade.
- `goal_reached` significa que o estado `goal:true` foi observado em pelo menos um tick. `goal_not_observed` significa que a gravação terminou sem essa observação: não distingue desistência, derrota, interrupção ou fim do intervalo de gravação.
- `recorded_time` usa quantidade de ticks gravados / FPS; `time_to_first_goal` usa `(índice do primeiro objetivo + 1) / FPS`, porque o primeiro estado é reportado após o tick 0. Os tempos representam a simulação, não relógio de parede, e são resumidos por mínimo, mediana, média e máximo em ms inteiros (arredondamento para o inteiro mais próximo, meio para longe de zero).
- `completion_rate_bps` usa pontos-base (10000 = 100%). `variant_minus_baseline_completion_bps` calcula a diferença entre taxas exatas antes de arredondar. Sem comparação exibível, a diferença é `null`.
- Uma coorte com menos de 3 sessões retorna só a quantidade e `suppressed:true`, sem medidas; só há distribuição de tempo até objetivo com pelo menos três objetivos observados. O agregador rejeita caminhos apontando para o mesmo inode, inclusive entre os grupos; arquivos duplicados como cópias independentes não podem ser detectados com esse critério.
- Contagens são opt-in por tipo exato (`--event`), abrangem todos os ticks e contam cada ocorrência mesmo quando repetida no mesmo tick. Só os nomes autorizados pelo operador são exibidos, ordenados alfabeticamente; um nome autorizado não observado retorna zero. Use tipos genéricos, nunca nomes, contatos ou identificadores pessoais.

## Contrato

Uma linha JSON com `version:1` e `ok`. Saída 0 para relatório disponível ou protegido pelo limiar; saída 2 para erro. Em erros de dados, diagnóstico estruturado com `scope` (baseline, variant ou policy), código `MR_PLAYTEST_CONSENT`, `MR_PLAYTEST_POLICY`, `MR_PLAYTEST_LIMIT`, `MR_PLAYTEST_DUPLICATE`, `MR_PLAYTEST_IO`, `MR_PLAYTEST_JSON`, `MR_PLAYTEST_VERSION`, `MR_PLAYTEST_TRACE` ou `MR_PLAYTEST_EVENT`, mais ordinal da sessão para erros de arquivo, sem identificar participantes ou caminhos. Erros de sintaxe de CLI seguem o argparse.

Até 64 gravações no total; cada uma é validada com os mesmos limites estruturais e de tamanho do comparador. No máximo 32 tipos a agregar, cada um com 1–64 caracteres ASCII [A-Za-z0-9_.:-] e inicial alfabética. As gravações são carregadas individualmente em memória, descartadas antes da próxima e nunca publicadas pelo programa. O módulo usa biblioteca padrão Python ≥3.9 e o leitor de telemetria do repositório.

Não implementa coleta opcional dentro de jogos exportados, captura de feedback, heatmaps, detecção de abandono, métricas de estabilidade/desempenho ou experimentos A/B automatizados. Não extrapole este resumo para métricas que a telemetria nativa não registra.

Para coleta explícita dentro de um player local, trilhas quantizadas e o
conversor do Gameplay Framework, consulte [Playtest portátil](PLAYTEST-PORTATIL.md).
O programa desta página continua sendo um resumidor das gravações nativas v1.
