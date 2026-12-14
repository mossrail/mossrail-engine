# Cache persistente do índice local · v1

Sem configuração adicional, o índice lê somente os documentos JSON
escolhidos e não abre o cache persistente. Para reutilizar a projeção
daqueles documentos entre invocações de CLI, habilite de forma explícita:

```sh
python3 tools/mossrail_project_index.py JOGO --source scenes/aula.json --cache
python3 tools/mossrail_project_index.py JOGO --source scenes/aula.json --cache
```

No Python: `ProjectIndex(root, persistent_cache=True)`. Sem essa opção
continua disponível apenas o LRU em memória da instância. O cache não
executa arquivos, faz varredura de diretórios de projeto nem envia dados.

## O que é reutilizado

O índice relê e hasheia **cada fonte escolhida**: o cache economiza a
interpretação e projeção JSON do documento inteiro, não a verificação
de bytes. Usa o caminho relativo e o SHA-256 dos bytes atuais.
Também fixa a identidade local (dispositivo/inode) da raiz e os hashes
dos arquivos de implementação que leem e projetam as fontes.
Copiar um projeto para outro diretório físico ou alterar a
implementação invalida esse cache; mover a mesma raiz no mesmo
sistema de arquivos pode manter sua identidade.

Assets são consultados e identificadores dos arquivos rechecados
mesmo quando a projeção está quente. O resultado e a regra de revisão
esperada para paginação não mudam. `reused_sources` soma as fontes
reutilizadas em memória ou disco. Com o cache ativado, o relatório
`index.persistent_cache` detalha `hits` reais em disco, `saved`
e o estado observado na abertura:

- `cold`: sem projeção anterior; `loaded`: projeção autenticada
  disponível, mas revisões específicas ainda podem não coincidir;
- `invalid`: projeção adulterada, incompatível ou fora do limite; a
  consulta reconstrói a partir das fontes e tenta gravar uma nova;
- `unavailable`: permissões, links ou arquivos inseguros impedem uso;
  `busy`: outra execução possui o lock. Ambos usam consulta fria
  sem alterar o snapshot.

## Limites e privacidade

O workspace recebe somente `.mossrail/project-index-cache-v1/`, com
diretório privado, chave HMAC própria, lock cooperativo e snapshot
local atomicamente substituído. A gravação fica limitada a 4 MiB por
snapshot (mais um único temporário e metadados pequenos) e 256 entradas.
A rodada conserva somente projeções dos documentos selecionados;
projeções grandes que não cabem ficam sem persistência. Não há banco,
daemon ou conexão externa.

O snapshot não guarda os documentos originais, texto de diálogos,
registros de execução, pixels/áudio ou caminhos absolutos. Guarda os
nomes, caminhos relativos, propriedades selecionadas e referências
que o índice já expõe, portanto mantenha-o privado e fora de entregas.
O HMAC confere integridade, não oculta esses metadados. O scanner usa
diretórios e arquivos regulares do próprio usuário, sem seguir links
de cache; o arquivo HMAC separado detecta adulteração sem a chave.
Não é sandbox contra programas que executam com a mesma conta do
usuário e conseguem acessar a chave e o workspace.

## Verificação

```sh
python3 tests/test_mossrail_project_index.py
python3 tests/test_mossrail_index_cache.py
```

A segunda prova usa processos separados, verifica reutilização real
até com o parser desabilitado, invalidando por mudança de bytes,
cópia da raiz e alteração do snapshot. Confere opt-in, conteúdo
omitido, mudanças de assets, limite de tamanho, lock, permissões,
symlink e FIFO.
