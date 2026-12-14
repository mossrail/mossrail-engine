# Recibos locais de falha de replay · v1

A ferramenta envolve uma execução **headless Linux** da Mossrail. Distingue
saída normal, exit diferente de zero, término por sinal e tempo excedido.
O recibo é compacto e não contém stdout/stderr, stack trace, core dump,
telemetria bruta, caminhos locais, nomes de projetos ou variáveis de
ambiente. O único detalhe da telemetria usado é o índice do último tick
contíguo completo, quando disponível.

```sh
python3 tools/replay_crash.py run \
  --project JOGO_SELADO --engine build/engine --frames 200 \
  --input entrada.json --timeout-ms 30000 --out /tmp/mr-run.json
python3 tools/replay_crash.py reproduce \
  --project JOGO_SELADO --engine build/engine \
  --receipt /tmp/mr-run.json --out /tmp/mr-reproduzido.json
```

- O projeto precisa ter o lock íntegro do [Kit](PROJECT-KIT.md). Os
  arquivos selados são copiados para uma pasta temporária privada e
  conferidos por tamanho e hash. O binário ELF local explícito também é
  copiado e fixado por SHA-256. A receita não fornece executáveis,
  caminhos de fontes, comandos, nem opções livres.
- O recibo registra schema, quantidade de ticks, orçamento em
  milissegundos, SHA-256 do lock, do binário e dos controles, os controles
  (lista estrita de quadros e teclas conhecidas), e o resultado.
  Um checksum do JSON canônico detecta alteração acidental, não autentica
  o autor. Leia o recibo antes de enviar a terceiros: mesmo apenas as teclas
  podem expor estratégia ou passos de reprodução.
- `outcome.kind` é `completed`, `exit`, `signal` ou `timeout`.
  O número positivo fica em `exit_code` ou `signal` conforme o tipo;
  um timeout é marcado pelo controlador, não confundido com um sinal
  recebido antes do prazo. `last_complete_tick` pode ser nulo, pois um
  crash pode deixar dados ainda no buffer do processo. Não procura logs
  fora do único arquivo nativo esperado. `telemetry_complete` indica
  que se leu toda a sequência no formato de streaming nativo.
- Na captura, saída 0 indica conclusão do processo, 1 falha capturada,
  2 preparação/arquivo recusado. Na reprodução, 0 indica que se
  observou **o mesmo** resultado (inclusive o mesmo progresso); 1 indica
  divergência. O recibo de saída nunca substitui um arquivo existente.
- A execução recebe apenas caminhos gerados na pasta temporária e
  ambiente mínimo. Descarta stdout/stderr direto em `/dev/null`,
  ajusta o limite de tamanho por arquivo a até 32 MiB e solicita
  `RLIMIT_CORE=0`; não conserva dumps. Um timeout encerra o grupo da
  sessão que a ferramenta criou para o filho. Só execute um binário
  local em que você confia: esses limites **não** são sandbox para
  binários arbitrários, nem controle global de políticas de crash do
  sistema. Não há trânsitos de rede iniciados pelo gerenciador.
- Limites: 1–3.600 ticks, 100–60.000 ms para o processo (exclui copiar e
  verificar o projeto), recibo de entrada até 512 KiB, leitura da
  telemetria até 8 MiB/64 KiB por linha e até 4.096 eventos de controle.
  O prazo usa tempo de parede; um problema de desempenho não é
  determinístico só por ter sido capturado.

Prova: `python3 tests/replay_crash.py build/engine`. Executa Ronda Neon
por 200 quadros nativos e reproduz a conclusão. Um programa ELF de
fixture, sem código do jogo, simula exit 37, SIGABRT e timeout; cada
resultado parcial é reproduzido com os mesmos pins. O teste tenta
vazar saída e caminho privados e confirma que as informações ficam
de fora. Também rejeita receipt adulterado, symlink, fonte não selada
e binário diferente, sem criar um novo recibo.

Complementa [cápsulas](REPLAY-CAPSULE.md) e
[comparação de replays](REPLAY-COMPARE.md). Não coleta dumps,
simbolização, crashes de processos externos, dispositivo físico ou
rede. Não promete que a saída escolhida poderá ser transmitida
alheia à autorização apropriada.
