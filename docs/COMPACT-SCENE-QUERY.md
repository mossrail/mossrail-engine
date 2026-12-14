# Consulta de cena com linhas compactas

Use `context query` quando a lista for lida por um agente e a repetição de
nomes de campos não ajudar. O comando antigo `query` conserva seu formato
de objetos e paginação por offset. A variante compacta é somente leitura.

```sh
./mossrail context query demos/scene-visual/clareira.json \
  --has sprite --fields id,world --limit 2 --max-bytes 1024
# Repita a mesma consulta acrescentando --cursor com next_cursor, se não nulo.
```

O JSON `mossrail.scene-query-compact/v1` tem `revision`, `total`, `fields`
(e sua ordem), `rows` como vetores paralelos e `next_cursor` nulo ou um token
opaco. Para reconstruir um objeto, associe cada valor na posição
`i` ao nome `fields[i]`. IDs de nó, valores, números e nulos não são
abreviados; não há campos de blobs de artes. `total` é o número de nós
que passam no filtro, não a quantidade na página.

A seleção é fixada no token junto com o hash SHA-256 dos bytes da cena e
o próximo offset. Reutilize a mesma relativa do projeto, filtro, ordem
dos campos, limite de linhas e limite de bytes. O argumento `--contains`
compara sem diferenças de caixa. Opcionalmente use `--expected-revision`
para exigir a revisão já na primeira página. Cena alterada devolve
`MR_CONFLICT`. Parâmetros incompatíveis, token truncado, fora de faixa ou
com checksum divergente devolvem `MR_QUERY_CURSOR`. Reinicie sem token em
vez de alterar os offsets manualmente. O token não é assinatura ou
autorização: seu checksum previne erros acidentais, não falsificação
deliberada. Não identifica o caminho absoluto, e não esconde a revisão.

O limite de linhas é 1–100 e o de bytes (UTF-8) vai de 384 a 65.536,
com padrão 8.192. Conta o JSON inteiro da página, inclusive a quebra de
linha. A CLI pode retornar menos linhas para cumprir o teto mantendo o
cursor no ponto certo. Se nem a primeira linha couber, reduza os campos
ou eleve o teto (`MR_QUERY_BUDGET`). Mais paginação reduz a saída,
não garante menor CPU/I/O: cada chamada resolve o grafo atual no C++,
inclusive para páginas pequenas. O teto mede bytes, não tokens de um
modelo específico.

Teste: `python3 tests/test_mossrail_compact_query.py build/engine --require-cli`.
Ele usa o resolvedor nativo para comparar os vetores com a consulta normal,
confere orçamentos/revisões/filtros, percorre páginas adaptativas sem
lacunas e executa também o comando oficial. Não inclui novos endpoints RPC
ou MCP; esses mantêm a interface v1.
