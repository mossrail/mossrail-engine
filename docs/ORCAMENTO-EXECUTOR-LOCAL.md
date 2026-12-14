# Orçamento do executor nativo local

Use o orçamento opcional somente em sessões gerenciadas `rpc` ou
`mcp`, com política explícita, projeto e ator declarados pelo
lançador e um binário nativo estático pinado. O lançador continua
responsável por escolher esses parâmetros: um projeto importado não
pode fornecer sua própria política, credencial ou identidade.

## Preparar o diretório do operador

- Use Linux com as condições do
  [executor isolado](SEGURANCA-COLABORACAO.md), incluindo Bubblewrap,
  seccomp e ELF estático compatível. O Makefile usa `-static`:
  `make -j2` produz `build/engine` quando o toolchain dispõe das
  bibliotecas estáticas necessárias. Fixe o SHA-256 de uma build
  **confiável**; calcular o hash de um binário recebido não o torna
  confiável.
- Provisione fora do workspace uma pasta privada do operador, modo 0700.
  Crie nela `slot-0.lock` e `slot-1.lock` vazios e `project.json`, os
  três modo 0600. O JSON tem exatamente `schema` (valor
  `mossrail.native-slots/v1`), `project`, `workspace_device` e
  `workspace_inode`. Os dois números são os valores locais de
  `stat` do diretório real, sem symlink. Uma cópia noutro diretório
  precisa de novo provisionamento; não substitua locks em uso.
- Sessões que precisam compartilhar o limite devem usar **o mesmo**
  diretório de slots provisionado. Não guarde nele chave, token ou
  arquivo da cena. A política fica separada e privada, fora do projeto.
  Os slots regulam subprocessos nativos, não concedem escrita. Ative
  escrita somente por uma decisão separada do operador.

## Exemplo descartável em RPC

Da raiz do pacote, após a build, execute em Bash. O caminho
`build/engine` no exemplo é a build local que você acabou de produzir
em fonte confiável. O fixture e a política são temporários:

~~~bash
set -euo pipefail
umask 077
lab=$(mktemp -d)
trap 'rm -rf -- "$lab"' EXIT
work="$lab/projeto"
budget="$lab/orcamento"
policy="$lab/politica.json"
static="$PWD/build/engine"
mkdir -m 700 "$work" "$budget" "$work/rooms"
printf '%s\n' '{"version":1,"nodes":[{"id":"Entrada","local":{"position":[7,5]}}]}' \
  > "$work/rooms/cena.json"
: > "$budget/slot-0.lock"
: > "$budget/slot-1.lock"
python3 - "$work" "$budget/project.json" "$policy" <<'PY'
import json, os, sys
from pathlib import Path
stat = os.stat(sys.argv[1], follow_symlinks=False)
Path(sys.argv[2]).write_text(json.dumps({
    "schema": "mossrail.native-slots/v1", "project": "world",
    "workspace_device": stat.st_dev, "workspace_inode": stat.st_ino
}), encoding="utf-8")
Path(sys.argv[3]).write_text(json.dumps({
    "schema": "mossrail.access-policy/v1",
    "rules": [{"project": "world", "actor": "editor",
               "tools": ["scene.inspect"], "directories": ["rooms"], "operations": []}]
}), encoding="utf-8")
PY
chmod 600 "$budget/project.json" "$budget"/slot-*.lock "$policy"
sha=$(sha256sum "$static")
sha=${sha%% *}
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"scene.inspect","params":{"path":"rooms/cena.json"}}' |
  ./mossrail --workspace "$work" --access-policy "$policy" --project-id world \
    --session-actor editor --engine "$static" --engine-sha256 "$sha" \
    --isolated-budget "$budget" rpc > "$lab/resposta.json"
python3 - "$lab/resposta.json" <<'PY'
import json, sys
reply = json.load(open(sys.argv[1], encoding="utf-8"))
assert reply["id"] == 1 and reply["result"]["nodes"] == 1, reply
print("Inspeção isolada: um nó, com revisão", reply["result"]["revision"])
PY
~~~

Para MCP, troque o subcomando final por `mcp` e use o handshake
MCP normal seguido de `tools/call` com `scene_inspect`. A mensagem
RPC do exemplo não substitui o handshake MCP.

## O que se limita

| Limite | Unidade e escopo |
|---|---|
| 2 slots | Subprocessos nativos concorrentes entre sessões cooperativas no mesmo diretório; não é um limite do host inteiro. |
| 128 quadros | Linhas de entrada do protocolo por sessão, não quadros do jogo. |
| 16 MiB de entrada e 16 MiB de saída | Contadores separados de bytes do protocolo por sessão, não tamanho de arquivo do projeto. |
| 32 tentativas nativas | Por sessão; uma tentativa com os slots ocupados também consome a cota. |

Limites de transporte encerram a sessão com diagnóstico. A recusa de saída
não desfaz uma transação já confirmada; consulte o histórico antes de
reenviar uma edição sem resposta. Uma tentativa
nativa recusada por concorrência ou cota não dispara um executor sem
isolamento. Em caso de concorrência, diminua o paralelismo e confirme
que todos os lançadores usam a pasta certa; não abra outra pasta para
contornar os slots. Se pin, sandbox, política ou provisionamento
falharem, corrija o ambiente em vez de desligar a proteção.

## O que não se garante

Não há separação por UID, cgroup, cota global, orçamento por conta ou
intermediação de todos os executores. Um processo fora deste protocolo,
ou outro processo privilegiado sob o mesmo UID, não fica confinado
pelos slots. O isolamento do subprocesso pinado não isola o código
Python anfitrião, nem transforma chaves e credenciais do operador
em dados que se possam colocar no workspace. Não exponha stdin/stdout
gerenciado como serviço remoto sem uma fronteira própria. Consulte a
[auditoria do §13](AUDITORIA-SEGURANCA-13.md): o aceite geral continua
parcial.
