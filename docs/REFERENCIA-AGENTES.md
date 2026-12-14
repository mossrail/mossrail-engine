# Referência Mossrail para agentes

**Edição:** BYOA 20. **Formato do índice:** `mossrail.agent-docs/v1`.
Comece pelo [contrato global](../AGENTS.md) e pelo [índice compacto](../llms.txt).
O [índice JSON versionado](agent-docs.v1.json) fixa caminhos e hashes dos
documentos e dos guias por módulo. Rode `./mossrail capabilities` para
descobrir a superfície do checkout em execução. Use `./mossrail docs index`
para obter o índice direto da CLI e `./mossrail docs index --check`
para conferir o checkout sem escrever.

| Objetivo | Fonte |
| --- | --- |
| Escolher o comando local | [Referência CLI](generated/CLI-REFERENCE.md) · [JSON](generated/CLI-REFERENCE.json) |
| Integrar via stdin/stdout | [Referência RPC/MCP](generated/RPC-MCP-REFERENCE.md) · [JSON](generated/RPC-MCP-REFERENCE.json) |
| Validar arquivos, eventos e operações | [Contratos de interface](CONTRATOS-INTERFACE.md) · [catálogo de schemas](../schemas/interface-catalog.v1.json) |
| Entender falhas, efeitos e custos | [Operações e diagnósticos](AGENT-OPERATIONS.md) · [JSON](AGENT-OPERATIONS.v1.json) |
| Executar um projeto mínimo ou um fluxo completo | [Guias e receitas](GUIAS-AGENTES.md) |
| Fazer manutenção da referência | [Guia de geração](GERAR-REFERENCIA-AGENTES.md) |

A [especificação](../MOSSRAIL_SPECIFICATION.md) define o objetivo da
engine. Ela também descreve trabalhos futuros. A referência cobre
interfaces reais da revisão, e não promete comandos ou APIs ausentes.
As ações do agente permanecem offline e localmente autorizadas.

## Atualizar sem perder a revisão

1. Atualize o contrato do módulo e seus exemplos quando mudar uma
   interface. Mudanças incompatíveis de formato exigem nova versão.
2. Rode o gerador em `tools/mossrail_agent_reference.py` e os testes.
   O modo `--check` reprova saídas desatualizadas sem gravar.
3. Rode `python3 tools/mossrail_docs_index.py --write` para registrar
   os novos hashes. Em revisão ou CI, use `--check`.
4. Preserve a correspondência com a build no checkpoint de fontes.
   O índice identifica bytes do checkout local; não é assinatura
   de autoria nem habilita publicação.

## Testar

`make test-agent-docs` confere a referência, o índice, os schemas,
as receitas e os diagnósticos expostos. As provas de schema usam
`jsonschema` em Python (dependência de teste, não da engine).
A execução usa artefatos temporários e não publica.

Para trabalhar com pouco contexto, veja [seleção, paginação e orçamento](CONTEXTO-AGENTES.md) e [as medições locais](EFICIENCIA-AGENTES.md).
