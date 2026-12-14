# Estrutura do repositório da Mossrail

O [catálogo da engine](../engine.layout.json) mapeia as pastas do tópico 70
a pontos de entrada e fontes reais. É um mapa estrutural da base C++/Web/Python,
não um catálogo de funcionalidades concluídas.

```sh
./scripts/check-engine-layout
./scripts/check-engine-layout --namespace runtime
./scripts/check-engine-layout --namespace mcp
```

O comando somente lê o índice, os descritores e o estado das referências.
Valida nomes, caminhos, a concordância índice/descritor e os arquivos
regulares. As instruções de uso dos descritores são texto informativo, não
comandos executados por esse verificador. O mapa usa caminhos relativos à raiz,
sem links simbólicos ou arquivos de build. O contrato JSON do índice está em
[`schemas/engine-layout.schema.json`](../schemas/engine-layout.schema.json).

## Caminhos antigos e novos

- `engine/` e `runtime/` encaminham para os módulos compilados atuais de
  `core/`, `graphics/`, `physics/`, `audio/`, `navigation/` e `parsers/`.
  A separação por linguagem preserva includes, alvos Make e formatos.
- `editor/`, `agent/`, `mcp/` e `sdk/` identificam superfícies reais e seus
  limites. O launcher `mcp/serve` é um atalho somente para stdio local,
  por padrão sem escrita. Rode a partir da pasta que quer inspecionar.
- `gameplay/`, `importers/`, `exporters/`, `plugins/` e `packages/` apontam
  para implementações, ferramentas e contratos que existem. Uma fronteira
  parcial ou experimental não implica SDK geral, loja de plugins, rede
  nem suporte a módulos escritos por terceiros.
- `examples/`, `benchmarks/` e `scripts/` descobrem exemplos, ensaios e
  automações existentes. Caminhos diretos em `cli/`, `schemas/`,
  `templates/`, `tools/`, `tests/` e `docs/` permanecem válidos.

Ao mudar um ponto de entrada, atualize o índice e o descritor correspondente
juntos. O pacote de fonte tem ambos, seus alvos relativos e os guias de
[contribuição](../CONTRIBUTING.md) e [segurança](../SECURITY.md). O teste
arquitetural deriva a árvore requerida da seção 70, verifica o pacote local
gerado por `tools/source_release.py` e mantém esse aceite separado dos tópicos
substantivos de runtime, SDK, plugins e distribuição.

## Provas reproduzíveis

- `python3 tests/test_engine_layout.py --source-release` compara o checkout ao
  pacote extraído e verifica a estrutura sem compilar.
- `python3 tests/test_engine_layout_cli.py` confere os links dos guias e a
  inspeção de namespaces, inclusive a rejeição de referências inseguras.
- `python3 tests/test_engine_layout_bootstrap.py --jobs 6` cria, extrai e
  verifica o pacote por SHA-256, compila em ambiente limpo, compara a
  inicialização MCP dos dois pontos de entrada e executa o replay nativo
  de Ronda Neon. Não publica o pacote nem instala dependências globais.
- Para reutilizar um binário de release local confiável, `--compiled-reference
  TAR_ANTERIOR ENGINE` compara o manifest SHA-256, todas as fontes C/C++ e o
  plano de build até a execução. Aponte apenas para um pacote anterior e um
  binário que você já verificou. Essa modalidade não alega recompilar a frio.
