# Verificar e promover um merge de árvore inteira

Este fluxo local recebe um **commit de merge já criado**, com dois pais:
primeiro a ponta local, depois a ponta recebida. O Mossrail **não** cria o
commit, não junta linhas, não resolve conflitos automaticamente e não faz
push. A prévia e a verificação não gravam nada no repositório. A promoção
é separada, exige conferência explícita e afeta somente uma referência
(ref) em `refs/heads/mossrail/`.

## Antes de começar

- Use um repositório Git **bare, dedicado, local e controlado pelo operador**.
  O namespace `refs/heads/mossrail/` deve existir. Deixe `HEAD` em um
  branch independente no topo (por exemplo, `refs/heads/main`) ou destacado.
  Use SHA-1 com objetos e referências soltos. Não use um checkout, links,
  hardlinks de objetos compartilhados, objetos empacotados, alternates,
  refs empacotadas, repositório shallow, config incluída, configuração
  de remoto ou manutenção simultânea. A configuração bare simples de
  `git init --bare --object-format=sha1` serve para o exemplo abaixo.
- Confira a procedência do repositório e dos quatro commits, em vez
  de aceitar hashes, caminhos, rótulos ou comandos vindos de um arquivo
  importado. Informe hashes completos de 40 hexadecimais. A base deve ser
  ancestral de ambas as pontas, mas não precisa ser a melhor base que o Git
  escolheria automaticamente. Escolher a base é responsabilidade do operador.
- A verificação percorre **as quatro árvores**. Aceita arquivos regulares
  nos modos Git 100644 e 100755, caminhos relativos UTF-8 NFC e diretórios
  suportados. Bloqueia symlinks, submódulos, nomes proibidos ou ambíguos,
  diretórios vazios explícitos e transições arquivo↔diretório. Não há
  exceção para um caminho fora da lista. Os limites incluem 128 caminhos
  revisados, 4.096 arquivos por inventário, profundidade 32 e 8 MiB por
  objeto solto; outros limites de travessia, bytes e objetos podem recusar
  árvores que estejam abaixo desses números isoladamente.
- A lista de `--path` cobre **todo** arquivo que muda da base para qualquer
  ponta, incluindo os dois nomes em uma renomeação. Caminhos iguais nas duas
  pontas e diferentes da base também precisam entrar na lista. Para cada
  conflito, informe uma escolha de arquivo inteiro: `--resolve CAMINHO=local`
  ou `--resolve CAMINHO=incoming`. Uma exclusão pode ser o lado escolhido.
  A verificação preserva automaticamente mudanças não conflitantes; não
  aceite um candidato com arquivos ou modos extras.

## Prova reproduzível em cópia descartável

Execute da raiz do pacote Mossrail, com **Bash, Git e Python 3**.
O bloco cria somente uma cópia temporária nova. Os comandos `git`
provisionam a fixture de confiança, não fazem parte da execução do scanner
do Mossrail e não se destinam a um projeto importado.

~~~bash
set -euo pipefail
lab=$(mktemp -d)
trap 'rm -rf -- "$lab"' EXIT
repo="$lab/bare"
mkdir -p "$repo" "$lab/home"
gitbin=$(command -v git)
g() {
  env -i HOME="$lab/home" PATH=/usr/bin:/bin LC_ALL=C \
    GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null \
    "$gitbin" --git-dir="$repo" -c core.hooksPath=/dev/null -c gc.auto=0 \
    -c user.name='Operador de teste' -c user.email='teste@example.invalid' "$@"
}
g init --bare --object-format=sha1 --initial-branch=main >/dev/null
mkdir -p "$repo/refs/heads/mossrail"
blob() { printf '%s\n' "$1" | g hash-object -w --stdin; }
tree() {
  printf '100644 blob %s\tcena.txt\n100644 blob %s\tmapa.txt\n' "$1" "$2" | g mktree
}
commit() {
  local tr=$1 label=$2
  shift 2
  printf '%s\n' "$label" | g commit-tree "$tr" "$@"
}

cena_base=$(blob 'Cena base')
cena_local=$(blob 'Posição local')
cena_incoming=$(blob 'Posição de entrada')
mapa_base=$(blob 'Mapa base')
mapa_incoming=$(blob 'Mapa novo de entrada')
base=$(commit "$(tree "$cena_base" "$mapa_base")" base)
local_tip=$(commit "$(tree "$cena_local" "$mapa_base")" local -p "$base")
incoming=$(commit "$(tree "$cena_incoming" "$mapa_incoming")" entrada -p "$base")
# Resolução deliberada: escolher a cena local e preservar o mapa novo.
candidate=$(commit "$(tree "$cena_local" "$mapa_incoming")" merge -p "$local_tip" -p "$incoming")
g update-ref refs/heads/mossrail/review "$local_tip"
args=(--branch review --base "$base" --local "$local_tip" --incoming "$incoming"
      --path cena.txt --path mapa.txt)

./mossrail --workspace "$repo" collab merge-plan "${args[@]}" > "$lab/plano.json"
# Leia o plano antes de adotar o hash. Deve haver um conflito em cena.txt.
python3 -m json.tool "$lab/plano.json"
plan=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["plan_sha256"])' "$lab/plano.json")
candidate_args=( "${args[@]}" --plan "$plan" --candidate "$candidate" --resolve cena.txt=local )

./mossrail --workspace "$repo" collab merge-verify "${candidate_args[@]}" --whole-tree \
  > "$lab/verificacao.json"
./mossrail --workspace "$repo" collab merge-promote "${candidate_args[@]}" --operator editor-um \
  > "$lab/revisao.json"
test "$(g rev-parse refs/heads/mossrail/review)" = "$local_tip"

# Leia as escolhas/escopo e a revisão completa antes de usar o hash de promoção.
python3 -m json.tool "$lab/verificacao.json"
python3 -m json.tool "$lab/revisao.json"
review=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["review_sha256"])' "$lab/revisao.json")

# Apenas a fixture temporária. Em um repositório real, esta linha é uma
# decisão separada do operador, nunca um passo disparado ao importar JSON.
./mossrail --workspace "$repo" collab merge-promote "${candidate_args[@]}" --operator editor-um \
  --approve-review "$review" > "$lab/promocao.json"
test "$(g rev-parse refs/heads/mossrail/review)" = "$candidate"
python3 -m json.tool "$lab/promocao.json"
~~~

A verificação deve declarar `scope: "whole-tree"`, dois caminhos
mudados e dois arquivos no resultado. Antes de aprovar, espere
`promoted: false`; depois da confirmação, `promoted: true`.
`merge-verify` **sem** `--whole-tree` continua limitado aos caminhos
explícitos e não prova que o resto da árvore esteja correto. A promoção
sempre faz a verificação completa, revalida as escolhas e confere o
`review_sha256` dentro da trava que protege a troca: só avança se a ref
ainda tiver a ponta local esperada (CAS).

## Falhas e recuperação

- **Escopo incompleto ou árvore inesperada:** mantenha as quatro pontas
  intactas e revise o diff inteiro em uma cópia controlada. Inclua todos
  os caminhos mudados, regenere o plano e faça outro candidato se houver
  arquivo, modo ou conteúdo não aprovado. Não use o verificador parcial
  para ignorar a falha.
- **Ponta divergente, trava ou I/O:** não sobrescreva nem repita no escuro.
  Leia o tip atual e confirme se o candidato realmente foi promovido.
  Se outro processo avançou a ref, descarte o hash de aprovação e refaça
  o plano com a nova ponta e uma base apropriada. Se houver arquivo de
  trava residual, confirme primeiro que nenhum processo o detém; preserve
  a ref e o repositório e use o procedimento local de recuperação Git do
  operador. O Mossrail não limpa travas externas automaticamente.
- **Chave de revisão divergente:** `--approve-review` espera o SHA-256 da
  **prévia da promoção**; não use `plan_sha256` ou
  `verification_sha256`. O recibo liga a revisão ao repositório local
  aberto, à referência, aos commits, às escolhas e ao rótulo de operador.
  Mudanças exigem nova revisão, não aceitar outro hash automaticamente.
- **Depois de promover:** o recibo é stdout local e pode ser arquivado pelo
  operador com os três JSONs e os commits pinados. Não há journal durável
  independente, prova de autoria, assinatura, aprovação remota, recuperação
  automática ou rollback de ref. Para corrigir um merge errado, prefira
  preparar fora deste fluxo um novo commit corretivo descendente do tip
  atual e revisá-lo no fluxo `branch-advance` de avanço sem reescrever
  histórico. Não retroceda a ref à força.

## Alcance no §13

Esta entrega cobre a verificação completa e a troca de **uma ref local** de
merge divergente, dentro da revisão explícita e do lock compartilhado com
create/advance. Os hashes detectam divergência de conteúdo/aprovação; não
autenticam o ator que invocou o shell. Os limites são os da árvore e da
leitura local, não cotas de CPU/execução do host inteiro. O fluxo não
substitui sandbox, autorização gerenciada por ator ou isolamento das
credenciais em outros pontos de entrada.

Permanecem fora deste aceite: trilha de Git autenticada e durável com
recuperação/rollback testados, isolamento e cotas agregadas de todos os
executores e cobertura sistemática dos importadores. O fluxo também não
integra branches ao editor ao vivo, nem promete suporte a repositório
remoto, resolução semântica ou conteúdo de código confiável. Consulte a
[auditoria do §13](AUDITORIA-SEGURANCA-13.md) para separar esses limites dos
controles já provados para cenas.

Para o perfil opcional com intenção durável e conciliação de uma ref,
consulte [journal local de promoção](MERGE-JOURNAL-LOCAL.md).
