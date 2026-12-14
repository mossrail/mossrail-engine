# Índice semântico local v1

Indexa JSON declarativo selecionado pelo operador, sem rede e sem modificar
o projeto. É uma fatia do tópico 7 da especificação, não um substituto para o
validador de cenas, compilador C++ ou auditor de licenças de assets.

```sh
python3 tools/mossrail_project_index.py . \
  --source demos/scene-visual/clareira.json \
  --source demos/portable/ronda-neon/project.json \
  --kind node --contains onça --limit 20

python3 tools/mossrail_project_index.py . \
  --source demos/scene-visual/clareira.json --diagnostics
```

- Projetos v1: atores, sprites, plataformas, eventos de SFX e referência a
  cena física, mapas, tabela de loot e trilhas. O uso de um sprite pode
  apontar para um arquivo ou para sua declaração dentro do próprio projeto.
- Cenas v1: nós, raízes, vínculos parentais, colliders 2D, sprites e links de
  trilhas de movimento. Diagnostica IDs duplicados, pais inexistentes, ciclos
  parentais e links quebrados/inseguros. Outras formas válidas de JSON de topo
  objeto recebem apenas um símbolo genérico de documento.
- Assets referenciados diretamente: categoria por extensão, presença e
  tamanho, sem abrir o conteúdo. Um arquivo JSON referenciado precisa ser
  incluído explicitamente no conjunto de fontes para virar um documento
  indexado; por exemplo, o índice só confirma o papel de uma cena física se
  ela tiver sido selecionada e reconhecida como cena.
- Consulta por tipo, nome sem distinguir maiúsculas/minúsculas, propriedade
  declarada, papel da relação, arquivo de destino ou ID de símbolo.
  `--incoming` devolve destinos referenciados pelo arquivo ou símbolo indicado.
  Cada linha tem ID lógico estável enquanto arquivo/tipo/nome não mudarem e
  localização JSON Pointer. Não devolve pixels, scripts, diálogo, valores dos
  componentes ou texto de instruções. Até 16 nomes de propriedades resumidos
  e até oito relações por linha; `reference_count` informa a contagem total.
- Resultados ordenados e paginados por `--limit` e `--offset`. Passe
  `--expected-revision` nas páginas seguintes: atualização das fontes ou dos
  metadados observados de um asset invalida a página anterior. A revisão é
  local ao workspace, não um hash portável de asset nem assinatura de origem.
  Diagnósticos são uma saída paginável separada.

## API de sessão

```py
from mossrail_project_index import ProjectIndex
index = ProjectIndex(".")
src = ["demos/scene-visual/clareira.json"]
first = index.refresh(src)
page = index.query(kind="node", limit=10, expected_revision=first["revision"])
again = index.refresh(src)          # segundo refresh reaproveita a extração
assert again["reused_sources"] == 1
```

As fontes são relidas e verificadas por conteúdo em todo refresh (evita
reutilização incorreta por mera igualdade de tamanho, ou de timestamp).
Arquivos JSON que não mudaram reutilizam só o resultado da extração
semântica; a API refaz a resolução de referências a cada refresh. O cache
LRU em memória limita-se a 256 documentos e 16 MiB de orçamento por
conteúdo/projeção; não persiste entre invocações do CLI. Um refresh falho
não substitui o snapshot publicado. Para concorrência entre aplicações,
use uma instância por sessão; não há watcher automático ou sincronização
entre threads nesta API.

Limites: 256 fontes JSON explícitas, até 8 MiB por fonte e 32 MiB totais;
até 8.192 símbolos, 16.384 referências e 16.384 diagnósticos por índice;
até 100 linhas por página. Caminhos relativos e visíveis, sem travessia
ou links; o índice usa os leitores por descritor do inventário da
engine. A inspeção detecta alterações durante a leitura, mas não é uma
transação global com editores externos. Uma categoria de asset não
certifica o formato do conteúdo, e ausência de uma referência indexada
não demonstra que o arquivo nunca é usado.

## Gates

```sh
python3 tests/test_mossrail_project_index.py -v
```

Cobertura: seleção real de Clareira e Ronda Neon, consultas e paginação,
cache incremental, mudanças de assets sem reparse, diagnósticos de
referência e ciclo, proteção contra caminhos privados/traversals e links,
limites, estado preservado em erro e ausência de payloads.
