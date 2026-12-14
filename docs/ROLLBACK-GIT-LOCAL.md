# Correção auditada de um merge Git local

`collab merge-rollback` corrige **um merge promovido e registrado, sem
trabalho posterior no branch**. É um avanço da referência, não um
`git reset`: o merge original permanece no histórico e sua intenção e
seu resultado não são apagados.

## Condições antes da correção

- Use o mesmo bare e o mesmo journal privado descritos em
  [Promoção com journal local](MERGE-JOURNAL-LOCAL.md). Localize o
  `transaction_id` original. O journal precisa confirmar um resultado
  `promoted`; a ponta viva deve ser exatamente o candidato promovido.
- A autoridade original tem de trazer **desde a promoção** as operações
  `["promote","reconcile","rollback"]`. Reutilize o mesmo grant do
  operador. Editar agora o arquivo de autoridade não estende uma
  transação registrada com grant diferente.
- Prepare, fora do comando Mossrail, um novo commit cujo **único pai**
  seja o merge promovido e cuja **árvore inteira coincida com a árvore
  original**, incluindo caminhos, bytes e modos. O comando não monta nem
  corrige um commit para você. Se houver commits posteriores, prepare uma
  correção convencional que preserve esse trabalho e passe por nova
  revisão; não tente trocar a ponta ou remover o histórico à força.

## Exemplo descartável

Use a fixture do [guia de árvore inteira](MERGE-ARVORE-INTEIRA.md) e os
dois blocos de promoção gerenciada do [guia do journal](MERGE-JOURNAL-LOCAL.md),
alterando a lista de operações da autoridade para as três acima
**antes** de criar a autoridade e promover. Execute a seguir na mesma
sessão Bash, com as variáveis e funções da fixture. Os comandos Git deste
exemplo são para o repositório descartável e confiável, não para um
repositório importado.

~~~bash
tx=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["transaction_id"])' \
  "$lab/promocao-gerenciada.json")
original_tree=$(g rev-parse "${local_tip}^{tree}")
corrective=$(commit "$original_tree" 'Correção: restaurar a árvore anterior' -p "$candidate")
rollback=(--branch review --authority "$authority" --journal "$journal"
          --transaction "$tx" --corrective "$corrective")
./mossrail --workspace "$repo" collab merge-rollback "${rollback[@]}" \
  > "$lab/previa-correcao.json"
test "$(g rev-parse refs/heads/mossrail/review)" = "$candidate"
python3 -m json.tool "$lab/previa-correcao.json"
~~~

Confira a transação, a ponta esperada e a árvore restaurada. Só então
use o SHA-256 da prévia específica da correção (não o hash de aprovação
do merge anterior):

~~~bash
review=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["review_sha256"])' \
  "$lab/previa-correcao.json")
./mossrail --workspace "$repo" collab merge-rollback "${rollback[@]}" \
  --approve-review "$review" > "$lab/correcao.json"
test "$(g rev-parse refs/heads/mossrail/review)" = "$corrective"
test "$(g rev-parse "${corrective}^{tree}")" = "$original_tree"
test "$(g rev-parse "${corrective}^")" = "$candidate"
python3 -m json.tool "$lab/correcao.json"
~~~

A prévia apresenta `rolled_back: false` e não altera a ref. A correção
confirmada apresenta `rolled_back: true`. Na confirmação, a verificação é repetida
sob a trava da ref e uma **nova** intenção e um **novo** resultado
pertencem à correção. Guarde os dois IDs e não reutilize a aprovação.
Se a execução for interrompida, consulte a conciliação com o
`transaction_id` **da correção**, que é apresentado na sua prévia:

~~~bash
correction_tx=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["transaction_id"])' \
  "$lab/previa-correcao.json")
./mossrail --workspace "$repo" collab merge-reconcile --branch review \
  --authority "$authority" --journal "$journal" --transaction "$correction_tx"
~~~

A conciliação observa a ponta; `--record` pode registrar um resultado
pendente quando ela coincide com uma das pontas esperadas. Não
reescreve um resultado existente e não move a ref. Se não houver
intenção, a ponta tiver avançado ou o resultado for ambíguo, preserve
o journal e os commits em vez de repetir a aprovação ou forçar um
avanço.

Este recorte não oferece reversão seletiva de arquivos, reset, rollback
após trabalho intermediário ou correção de branches remotos. O journal
local e seu grant privado não autenticam identidade de forma
independente nem substituem isolamento e auditoria do host. O §13
permanece parcial.
