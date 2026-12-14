# Cápsula local de reprodução · v1

A cápsula reúne entrada validada, telemetria-base e os identificadores exatos
necessários para repetir um replay headless Linux. Não inclui o binário
nem os arquivos-fonte do jogo. É um recorte do tópico 57.

```sh
# Trabalhe numa cópia do jogo. No exemplo, a migração sela o projeto local.
cp -R demos/portable/ronda-neon /tmp/ronda-capsule
./mossrail --workspace /tmp/ronda-capsule project migrate --id ronda-capsule
python3 tools/replay_capsule.py export --project /tmp/ronda-capsule \
  --input /tmp/ronda-capsule/input.json --frames 200 --out /tmp/ronda-replay.json
python3 tools/replay_capsule.py reproduce --project /tmp/ronda-capsule \
  --capsule /tmp/ronda-replay.json
```

O replay usa o mesmo comando C++ nos dois lados, com `--headless 1`
e `--ecs 1`. O projeto precisa ter um lock v1 válido e sem divergências.
O fluxo copia para uma pasta temporária privada apenas os arquivos que o
lock atesta, conferindo cada tamanho e SHA-256 antes da execução. Um
projeto idêntico com o mesmo ID e lock pode estar em outro caminho.
A cópia temporária e o arquivo de entrada são descartados após a execução;
não há upload. Por padrão, a engine local é `build/engine`. Só indique
um binário Linux que você já confia: a ferramenta executa o binário local
escolhido, cuja cópia privada recebe o SHA-256 registrado no resultado.
A cápsula não escolhe executável, comando, pasta ou caminho de saída.

O JSON canônico tem versão, ticks, ID/entrada/hash do lock, hash do
binário, entrada com hash, telemetria-base em base64 com hash e hash
do snapshot ECS final. Não é uma assinatura de autoria ou autorização.
Telemetria e eventos podem conter IDs e outros estados internos do jogo:
revise a cápsula antes de compartilhá-la. A criação nunca sobrescreve
uma cápsula existente; escolha uma saída fora dos arquivos selados.

Por padrão a reprodução exige o mesmo binário. Para diagnosticar uma
mudança, use `--allow-engine-change` junto a `--engine` apontando para
outro binário local confiável ou `--current-input INPUT.json` para testar
uma entrada diferente. O relatório identifica quando os hashes da engine
ou da entrada diferem. A comparação sem tolerâncias é por conteúdo e
mostra a primeira alteração com caminho no JSON e, separadamente, o
primeiro tick divergente. A checagem ECS do último tick é byte a byte.
Um delta somente de metadados ou do ECS pode não ter tick divergente.
`telemetry_bytes_equal` também indica se os bytes do JSON são idênticos.

Saídas: código 0 para exportado ou reproduzido; 1 para divergência;
2 para arquivo, projeto, limites ou execução inválidos. Limites v1:
1–3.600 quadros, até 4.096 eventos JSON com teclas conhecidas, cápsula
até 26 MiB, baseline até 16 MiB e 30 segundos para a execução nativa.
As mesmas restrições de arquivos regulares do Kit valem para o projeto.

Validação: `python3 tests/replay_capsule.py build/engine` produz duas
cápsulas idênticas, repete os 200 ticks do jogo real em cópia local e
inverte a entrada no tick 120 para verificar a primeira divergência.
Também verifica arquivo adulterado, engine diferente, input inválido,
FIFO/link e drift do projeto.

A cápsula por si não contém rede, core dumps, vídeo ou áudio bruto. O
[cursor de checkpoints](REPLAY-VIAGEM-NO-TEMPO.md) reutiliza a cápsula
para avançar e retroceder; consulte também o [fluxo de replay](REPLAY-WORKFLOW.md).
