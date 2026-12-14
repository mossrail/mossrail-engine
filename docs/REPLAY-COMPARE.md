# Comparação de replays nativos · protocolo 1

Subrequisito de comparação e divergências do [tópico 57](../MOSSRAIL_SPECIFICATION.md), também utilizável como regressão de gameplay (tópicos 52–53). O comparador consome os arquivos nativos, não executa regras vindas dos arquivos e não requer agentes ou modelos integrados.

~~~sh
build/engine --project demos/portable/ronda-neon --frames 200 \
  --input demos/portable/ronda-neon/input.json --out /tmp/mossrail-baseline \
  --scale 1 --capture 1
# Grave novamente com a revisão a testar, mesmo projeto, input, seed e quantidade de ticks.
build/engine --project demos/portable/ronda-neon --frames 200 \
  --input demos/portable/ronda-neon/input.json --out /tmp/mossrail-current \
  --scale 1 --capture 1
python3 tools/replay_compare.py --baseline /tmp/mossrail-baseline/telemetry.json \
  --current /tmp/mossrail-current/telemetry.json
python3 tests/replay_compare.py build/engine
~~~

## Política estável

- Compara por índice de simulação nativo (base zero). Não procura alinhamento por tempo, nem ignora frames ausentes; cada tick presente só de um lado é uma divergência.
- Compara metadados por chave, inclusive versão, FPS, resolução lógica e seed. Ignora somente `scale` e `gif_first_frame` por serem opções de captura. `frame_count` é validado e representado pelos totais e diferenças de ticks.
- Ordem de chaves JSON não significa mudança. Entidades são emparelhadas pelo ID estável, não pela posição na lista; IDs duplicados são inválidos. Outras listas mantêm ordem e multiplicidade, inclusive eventos e colisões. Campos extras são comparados; campo ausente não equivale a nulo. Um nó inteiro ausente ou de tipo diferente conta como uma divergência estrutural, sem enumerar toda a subárvore.
- Por padrão, igualdade numérica decimal exata; booleanos nunca contam como números. Só se tolera diferença quando há um caminho exato declarado e ambos os lados são números. Não há padrões globais, arredondamento, tolerância relativa nem tolerância de metadados ou eventos. Uma tolerância não usada é erro de política, para detectar caminhos digitados incorretamente. Ex.: `--tolerance '["entities","player","pivot",0]=0.01'`. A regra permite somente `abs(atual - base) <= limite` e mantém a contagem `tolerated_differences`. Campos críticos sem tolerância continuam estritos.
- A primeira diferença é em metadados (`tick:null`) se houver alguma, senão no primeiro tick divergente. Dentro de cada tick ou metadado, o caminho é percorrido por ordem lexicográfica de chaves e por índices crescentes de listas. `path` usa segmentos JSON e aceita ID como chave de entidade. Números no diagnóstico são strings decimais etiquetadas com o tipo para não perder precisão; subárvores são descritas pelo tipo/tamanho e strings longas pelo início/tamanho.

## Contrato de automação

Uma linha de JSON em stdout: versão `1`, `ok`, total de ticks por lado, contagens de diferenças, `first_difference`, agrupamento por campo de primeiro nível/scope e amostra agrupada por tick. `--max-ticks N` limita apenas a amostra (0–128, padrão 20); `omitted_ticks` informa quantos ticks não estão exibidos. Máximo de 128 grupos de campo, com `unlisted_field_differences` cobrindo diferenças omitidas dos grupos. Campo `null` descreve o tick inteiro ausente. Saídas: `0` equivalente sob a política, `1` divergência, `2` arquivo/política inválidos. Códigos: `MR_REPLAY_VALUE`, `MR_REPLAY_TYPE`, `MR_REPLAY_ADDED`, `MR_REPLAY_REMOVED` para divergências; `MR_REPLAY_IO`, `MR_REPLAY_JSON`, `MR_REPLAY_VERSION`, `MR_REPLAY_LIMIT`, `MR_REPLAY_TRACE`, `MR_REPLAY_POLICY` para erros de entrada. Erros de sintaxe da própria CLI (parâmetro obrigatório ausente, por exemplo) seguem o uso padrão do argparse.

Entrada UTF-8 restrita a arquivos regulares de até 16 MiB, 100.000 ticks, 2 milhões de valores, profundidade 24, chaves e IDs de até 128 caracteres e números de até 64 caracteres com expoente e magnitude ajustada limitados a ±100. Até 128 tolerâncias, cada argumento com no máximo 2048 caracteres. Não há leitura incremental além desses limites nem captura de stack trace, gravação de checkpoints, comparação de GIF/PNG/WAV ou viagem no tempo. O comparador só atesta os dados observáveis reportados pelo motor no replay; estados internos não registrados podem divergir sem alterar esta saída.

Para regressões de gameplay mais rápidas, grave **os dois lados** com
`--headless 1` no lugar de `--scale` e `--capture`. As capturas sem render
são marcadas com `visual_diagnostics:false` e não incluem avisos oriundos do
rasterizador. Não misture os modos em uma comparação que exige igualdade.
