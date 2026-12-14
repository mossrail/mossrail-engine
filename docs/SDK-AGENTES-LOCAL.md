# SDK e API local para agentes (§6)

A API usa o workspace local, sem conta, serviço externo ou modelo obrigatório.
A CLI e os arquivos do projeto continuam suficientes. Partindo do pacote fonte,
rode `make -j2` para os métodos que precisam da validação nativa.

`./mossrail api describe` imprime o catálogo `mossrail.agent-api/v1` com
métodos reais, campos obrigatórios, efeitos e referências para [contratos
versionados](CONTRATOS-INTERFACE.md). A descoberta aponta para schemas de
tipo, componentes/sistemas ECS e recursos com seus comandos. Esses recursos
não são automaticamente expostos como RPC. `mossrail.capabilities` descreve
o escopo efetivo do transporte usado; no MCP opcional, use `tools/list`.

```sh
PYTHONPATH=tools python3 - <<'PY'
from pathlib import Path
from mossrail_agent_sdk import RpcClient
from mossrail_agent_events import watch

path = 'demos/scene-visual/clareira.json'
with RpcClient(Path.cwd()) as client:
    caps = client.call('mossrail.capabilities')
    view = client.call('scene.inspect', {'path': path})
    print(view['revision'], caps['session_write_enabled'])
    for change in watch(client, path, view['revision'], timeout=2, max_events=1):
        print(change['revision'])
PY
```

`RpcClient(workspace, cli=None, engine=None, allow_write=False, timeout=3)`
abre `mossrail rpc` por stdin/stdout. `UnixClient(socket_path, timeout=3)`
conecta a um listener local. Ambos enviam chamadas JSON-RPC delimitadas por
linha, conferem o ID da resposta e fecham o transporte ao sair do contexto.
`SDKError` informa `code`, `rpc_code`, `request_id` e `outcome_unknown`
quando aplicável. Nenhum cliente repete uma escrita por conta própria.

## IPC Linux e escopo

```sh
D=$(mktemp -d)
chmod 700 "$D"
./mossrail --workspace . api serve --socket "$D/agent.sock" \
  --method mossrail.capabilities --method scene.inspect --method scene.watch
```

O listener exige diretório do dono em modo 0700, socket 0600 e cliente do
mesmo UID. Não toma o lugar de um arquivo existente. O protocolo local não
oferece lotes; suporta até quatro pares, 64 mensagens, 2 MiB de entrada e 2
MiB de saída por conexão, cinco segundos ociosos e 30 segundos de sessão.
Máquinas locais que permitem sockets conectados sem descoberta por caminho
podem usar `api session-fd --fd N` com um descritor UNIX stream já conectado e
passado pelo processo host, e `UnixClient.from_socket(conn)` do outro lado.
Esse modo não cria listener, usa as mesmas verificações e aceita um único
par. Nenhuma rota usa HTTP remoto.

Para permitir edição, o host precisa nomear cada método de escrita, declarar
`--allow-write` e fixar `--actor editor`. O serviço rejeita outro ator no
payload. O rótulo identifica o autor no histórico, não um principal remoto.
O modo gerenciado por política e aprovações assinadas continua separado em
RPC/MCP stdio. O socket local não protege contra processos do próprio UID com
acesso direto ao workspace. Use um cliente separado por tarefa ou sessão.

## Revisão, evento e cancelamento

Passe o caminho relativo e o `expected_revision` devolvido por inspeção.
Revise `scene.apply` com `dry_run:true` quando o método estiver disponível.
Em caso de concorrência, uma revisão antiga falha em vez de rebasear
silenciosamente. Se uma operação expirar após o envio, confira a revisão
e `scene.history` antes de tentar outra transação. O ID não é uma chave de
deduplicação. `scene.revert` é uma transação explícita, não um cancelamento.

`watch(client, path, after_revision, ...)` entrega a revisão observada
quando ela muda, com polling local limitado e cancelamento cooperativo via
`threading.Event`. O timeout sem alteração não gera evento. Edições que
ocorrem e são revertidas entre duas leituras podem não aparecer; não é um
log de reprodução. Parar a espera não interrompe uma escrita confirmada
nem garante que o servidor não tenha concluído uma escrita em andamento.

`make test-agent-api` roda a integração e os testes de eventos. O teste de
listener por caminho requer que o ambiente permita criar sockets UNIX;
processo e transporte por descritor conectado são cobertos separadamente.
