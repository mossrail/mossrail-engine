# Promoção com journal local e conciliação

Use este fluxo em um repositório **bare, dedicado, local e sob controle
do operador**, com uma árvore e um candidato já preparados. Os requisitos
de objetos soltos, dos dois pais e da cobertura de todos os caminhos
mudados continuam os do [guia de árvore inteira](MERGE-ARVORE-INTEIRA.md).
A rota com journal é opcional: uma promoção legada sem journal não
produz os registros descritos aqui.

## Preparar a autoridade e o journal

O arquivo de autoridade pertence ao operador no host, fora do
repositório e inacessível a outros usuários locais. Ele não é um
recibo, não contém chave e não pode ser escolhido por dados importados.
Associa o identificador do repositório a projeto, ator, branch e operações
permitidas. Providencie um diretório próprio para o journal, já existente,
fora do bare, com modo 0700. Não o coloque sob controle de versão, em
workspace de execução de terceiros ou em um diretório compartilhado.

O exemplo usa o mesmo Bash e as variáveis `lab`, `repo` e
`candidate_args` do guia, em uma **fixture descartável**. Execute o
bloco a seguir **em vez** da confirmação final legada daquele guia.
O hash do repositório vem de nova prévia legada, sem atualizar a ref.
Em uso real confira a proveniência da cópia e escolha os rótulos no host;
não copie um arquivo de autoridade de outro repositório.

~~~bash
umask 077
journal="$lab/journal"
authority="$lab/autoridade.json"
mkdir -m 700 "$journal"
./mossrail --workspace "$repo" collab merge-promote "${candidate_args[@]}" \
  --operator editor-um > "$lab/previa-legada.json"
python3 - "$lab/previa-legada.json" "$authority" <<'PY'
import json, sys
from pathlib import Path
preview = json.loads(Path(sys.argv[1]).read_bytes())
doc = {
    "schema": "mossrail.collab-ref-authority/v1",
    "repository_sha256": preview["review"]["repository_sha256"],
    "project": "mundo",
    "actor": "editor-um",
    "branch": "review",
    "operations": ["promote", "reconcile"]
}
with Path(sys.argv[2]).open("x", encoding="utf-8") as out:
    json.dump(doc, out)
PY
chmod 600 "$authority"
./mossrail --workspace "$repo" collab merge-promote "${candidate_args[@]}" \
  --operator editor-um --authority "$authority" --journal "$journal" \
  > "$lab/previa-gerenciada.json"
python3 -m json.tool "$lab/previa-gerenciada.json"
~~~

Leia a prévia gerenciada antes de confirmar. Confira a autoridade, a ref,
as pontas, o candidato e as escolhas por conflito. Use o SHA-256 da
**mesma prévia gerenciada**, não o da prévia legada, do plano de
mesclagem ou da simples verificação. Esta é uma ação separada:

~~~bash
approved=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["review_sha256"])' \
  "$lab/previa-gerenciada.json")
./mossrail --workspace "$repo" collab merge-promote "${candidate_args[@]}" \
  --operator editor-um --authority "$authority" --journal "$journal" \
  --approve-review "$approved" > "$lab/promocao-gerenciada.json"
python3 -m json.tool "$lab/promocao-gerenciada.json"
~~~

A prévia não altera a ref nem registra intenção. Na execução aprovada,
a promoção revalida as entradas sob a trava da ref, liga a confirmação
à revisão exata e registra a intenção local de forma durável antes da
troca. A ref só avança se ainda apontar para a revisão original esperada.
O resultado é registrado separadamente, sem reescrever a intenção.
Mantenha o `transaction_id` de 64 hexadecimais e os relatórios para comparar o que foi
solicitado com o que foi observado depois.

## Depois de uma interrupção

Leia a ponta atual e localize a intenção pelo ID da transação no journal
privado. Não trate ausência de resposta como garantia de que a ref ficou
intacta. Em particular, não reenvie a aprovação antiga para testar.
Substitua `TXID` pelo ID exato da operação e comece sem gravar:

~~~bash
./mossrail --workspace "$repo" collab merge-reconcile --branch review \
  --authority "$authority" --journal "$journal" --transaction TXID
~~~

Use a mesma autoridade (o grant exato da intenção, com as duas operações
autorizadas desde o início). O campo `observed` distingue três observações: a ref ainda aponta para a versão
original; aponta para o candidato; ou não aponta para nenhum dos dois.
Nada disso, isoladamente, identifica quem avançou a ref ou prova que ela
ficou imóvel desde a intenção. Se for necessário registrar o resultado
observado de uma operação pendente, execute a mesma consulta com
`--record`, depois de conferir a observação. Se a ponta não for nenhuma das duas,
o comando recusa gravar. O `journal_outcome` tem `status` (`promoted`
ou `not_promoted`) e `source` (`cas` ou `observed`). O comando não move a ref,
não cria commit, não reaplica o merge e não desfaz a promoção.

Se a ponta divergiu, preserve o journal, os commits e a ref e investigue
em uma cópia controlada. Não force recuo nem apague a intenção ou o lock
para abrir caminho a outro avanço. Trate um registro existente como
resultado histórico; uma observação posterior da ref não o substitui.
Corrija um merge errado com um novo commit descendente preparado e
revisado separadamente.

## Fronteira de confiança

A autoridade e o journal são arquivos do operador local. Permissões
privadas, checagens de integridade e ausência de sobrescrita pela CLI
não tornam o journal inviolável contra código do mesmo UID ou contra
um administrador. O rótulo de ator não é autenticação independente;
o hash de revisão não é assinatura, chave, credencial pessoal ou
aprovação remota. A durabilidade depende do filesystem local e não
substitui backup, segregação de privilégios, auditoria independente ou
teste de recuperação operacional. Não rode manutenção Git concorrente
nem use este procedimento como rollback automático.

O §13 continua parcial: este fluxo melhora o registro e a conciliação
de uma ref local, mas não oferece autoria autenticada, isolamento
geral dos executores, cotas agregadas, rollback auditado para Git ou
cobertura de todos os importadores.

Para o recorte opt-in de restaurar a árvore anterior por um novo commit,
veja [correção auditada de merge](ROLLBACK-GIT-LOCAL.md).
