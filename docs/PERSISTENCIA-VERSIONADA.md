# Persistência versionada (§44)

Para retomar a simulação 2D nativa Linux headless, use `--save-root`,
`--save-slot` e, para gravações periódicas, `--autosave 30`.
Para continuar, use `--resume 1` em outra pasta de saída e passe
a entrada do trecho seguinte. Veja [Persistência nativa](PERSISTENCIA-NATIVA.md)
para controles, formato, integridade e limites. Não confunda o
`next_frame` do jogo com a revisão `rev` do banco.

## Perfis, preferências e mundos

```sh
D=$(mktemp -d)
cat > "$D/estado.json" <<'JSON'
{"version":1,"profile":{"id":"jogador","options":{"som":true}},"worlds":{"ronda":{"entities":{},"components":{}}}}
JSON
python3 tools/mossrail_save.py --db "$D/save.sqlite" put \
  --scope local --owner jogador --slot campanha --expected 0 "$D/estado.json"
python3 tools/mossrail_save.py --db "$D/save.sqlite" get \
  --scope local --owner jogador --slot campanha --out "$D/verificado.json"
```

O banco em SQLite deve ficar em uma pasta privada 0700. Cada revisão
mantém perfil, configurações, preferências, mundos e mapas de entidades
e componentes. A migração v1 move `options` para `preferences`, sem
reescrever o original. `expected:0` exige slot vazio; na próxima
gravação, use a revisão atual verificada. O banco reutiliza blocos de
conteúdo inalterados dentro do slot: não é diff por campo nem merge.

`put --autosave` envia o snapshot validado à fila real de escrita; o
comando espera o recibo. Use `SaveQueue.submit()` se precisar continuar
executando antes do commit. A fila tem limite e devolve erros no
`Future`; ela não agenda ticks por si só. O agendamento da partida é
o `--autosave` nativo.

Recupere explicitamente uma revisão verificada com `get --recover`.
Ela não muda o cabeçalho corrompido. Para voltar a gravar, exporte o
estado recuperado com `--out` para um arquivo novo privado e crie
outro slot. O histórico não substitui um backup independente.

## Transportar um checkpoint real

Com o checkpoint original e o ECS exportado por `--ecs 1`:

```sh
python3 tools/mossrail_save.py --db "$D/save.sqlite" capture-native \
  --scope local --owner jogador --slot checkpoint --world ronda --expected 0 \
  --checkpoint CAMPANHA.save.json --ecs world.ecs.json
python3 tools/mossrail_save.py --db "$D/save.sqlite" extract-native \
  --scope local --owner jogador --slot checkpoint --world ronda --out "$D/retomada.save.json"
```

O export restaura os mesmos bytes do envelope nativo, não cria uma
versão modificada para outro projeto. A engine ainda valida
compatibilidade, hash do conteúdo e estado antes de retomar.

## Cópia independente e autoridade

O serviço opcional `serve --bindings ARQUIVO --port 0` escuta em
127.0.0.1 e informa a porta escolhida. Tokens aleatórios são ligados
a um par fixo `[escopo,dono]` pelo operador. Tanto o mapa quanto o
arquivo do token devem ser 0600. Não guarde tokens no repositório,
em argumentos, logs ou mensagens. Um token local não escreve o save
autoritativo `server` de uma partida.

`sync --direction push|pull` exige escopo/dono e um `--expected` do
destino. Use `--port` para o backup no mesmo host. Para um host
configurado pelo operador atrás de HTTPS, informe explicitamente
`--https-origin` e a CA de confiança em `--ca-file`. A origem HTTPS
não aceita caminhos ou redirecionamentos; o cliente verifica certificado
e autoridade antes de enviar o estado. Não se inicia nuvem
automaticamente, não se registra provedor externo e não se publica a
porta do servidor local. A prova TLS usa loopback, não uma nuvem real.
O transporte separa dados de jogador e do servidor, não implementa
um protocolo de partidas multiplayer.

A recuperação de revisão protege contra corrupção detectada no estado;
não garante recuperação de um banco inteiro perdido ou de um atacante
com acesso ao mesmo usuário. Proteja bases e exports separadamente.
