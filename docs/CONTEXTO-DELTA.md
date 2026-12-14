# Contexto compacto de cena para agentes

O agente pode ler um resumo da árvore e pedir apenas o delta de campos
necessários, sem incluir imagens ou tracks inteiros. O nativo valida as
cenas antes de resolver o resultado. Ambos os comandos são locais e
somente leitura. Copie o SHA-256 atual de `mossrail inspect`.

```sh
python3 tools/mossrail_context_delta.py --workspace PROJETO \
  summary cena.json --expected-revision SHA_ATUAL --limit 6

python3 tools/mossrail_context_delta.py --workspace PROJETO \
  summary cena.json --expected-revision SHA_ATUAL --parent Clareira --depth 2 \
  --contains 'onça' --limit 6

python3 tools/mossrail_context_delta.py --workspace PROJETO \
  delta cena.json --base-revision SHA_ANTERIOR --expected-revision SHA_ATUAL \
  --kind changed --fields id,parent,local --limit 8
```

## Hierarquia, IDs e projeções

- `summary` percorre raízes ou filhos do `--parent` pelo ID exato. Com
  profundidade 0, só lista a primeira camada; até profundidade 8 para
  expandir. Cada item traz quantidade de filhos e agregados da subárvore:
  nós, sprites, trilhas, colisores e altura em arestas. Os agregados não
  são truncados pela profundidade de exibição ou por filtros.
- `delta` compara a cena atual com a revisão anterior retida no journal.
  Contagens globais incluem adições, remoções, mudanças e ajustes da
  cena. Os dados de cada item são seletivos: `id`, `parent`, `local`,
  `world`, `collider2d`, `collider2d_world`, `sprite_digest`,
  `track_digest`, `other_digest`. `changed_fields` mostra todos os campos
  modificados, ainda que só um tenha sido solicitado. `parent` no delta
  usa a identidade estável do pai. `--contains` busca em rótulos antes e
  depois de uma renomeação e ignora maiúsculas/minúsculas.
- Por padrão, `stable_id` é `id:<id de cena>`. As alterações no corpo
  ou no parentesco não mudam a identidade. Uma renomeação sem chave
  persistente é adição/remoção, não uma correspondência adivinhada.
  Em cenas produzidas para agentes, o autor pode acrescentar uma chave
  única `agent_uid` no objeto do nó. Ela usa 1–64 caracteres ASCII
  alfanuméricos, ponto, hífen ou sublinhado, começando em alfanumérico.
  As operações de cena da CLI a preservam e o delta usa `uid:<agent_uid>`
  mesmo na renomeação. Não assuma preservação da chave por editores
  externos que reescrevem o JSON. A identidade vale dentro da cena.

## Paginação confiável

Repita o pedido com a mesma revisão, escopo, filtros, campos e limite e
acrescente `--cursor TOKEN` usando `next_cursor` da página anterior.
Qualquer alteração desses parâmetros rejeita o cursor, e um arquivo novo
gera conflito se o SHA fixado não corresponder. Os itens da árvore seguem
pré-ordem, ordenando os irmãos por identidade; os itens do delta seguem
identidade. O cursor é um comprovante de contexto da consulta, não um
token de autorização. O acesso segue as restrições do workspace local.
Cada página contém entre 1 e 60 posições solicitadas, até 96 KiB de JSON;
use limites menores e projeção estreita para registrar só o necessário.
Snapshots que não estão mais no journal não são reconstruídos. Nenhum
cache persistente, chamada de modelo ou arquivo remoto é necessário.

## Prova reproduzível

```sh
python3 tests/test_mossrail_context_delta.py build/engine
```

O teste usa a Clareira real, anota um UID em cópia temporária, faz
transação real pela CLI, compara a hierarquia paginada e três páginas
de delta contra a revisão anterior. Verifica que a identidade anotada
resiste à renomeação, a não anotada não gera pareamento incorreto,
e alteração do filtro/revisão rejeita o cursor. Os pedidos de leitura
não mudam os bytes da cena nem dos recibos do journal.
