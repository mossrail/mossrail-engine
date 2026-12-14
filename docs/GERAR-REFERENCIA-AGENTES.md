# Gerar a referência de comandos para agentes

As referências são derivadas do executável local e dos protocolos em
funcionamento, não de uma lista que imita a ajuda. Elas cobrem as
interfaces que já existem nessa revisão. Operações previstas pela
especificação, mas ainda não implementadas, não são apresentadas como
disponíveis aqui.

- [CLI em Markdown](generated/CLI-REFERENCE.md) e [JSON](generated/CLI-REFERENCE.json)
- [JSON-RPC/MCP em Markdown](generated/RPC-MCP-REFERENCE.md) e [JSON](generated/RPC-MCP-REFERENCE.json)

## Reproduzir

```sh
make -j2
python3 tools/mossrail_agent_reference.py
python3 tools/mossrail_agent_reference.py --check
python3 tests/test_mossrail_agent_reference.py
```

O gerador percorre o `--help` real de `./mossrail`, inclusive os
subcomandos. Para a CLI C++, inclui a ajuda global de `build/engine`
e dos grupos com suporte próprio a `--help`. Um índice de sintaxe
separado transcreve as invocações das ajudas nativas, incluindo `rigid-2d`,
`rigid-shape-2d` e `schema`, sem executar uma flag de ajuda que esses
comandos não precisam reconhecer. Entradas anunciadas em
`capabilities` são tratadas como dados e ligadas aos guias; não se
executam comandos declarados nessas entradas.

O JSON-RPC real fornece limites, parâmetros, campos obrigatórios e
efeitos. Para MCP há um handshake stdio e `tools/list` reais, nas
duas superfícies: padrão somente leitura e escrita local opt-in.
Os esquemas publicados vêm dessa negociação, não de inferência.
A única ferramenta chamada durante a negociação é a de capacidades,
inclusive no modo de escrita. Cada transporte usa uma pasta
temporária vazia e nenhum serviço externo.

Os quatro arquivos não têm caminho da máquina, data ou hora.
`--check` retorna 1 se falta um artefato ou se o conteúdo divergiu
da interface atual, sem regravá-lo. Falhas de ambiente retornam 2.
`--out DIR` permite gerar em outra pasta; o padrão é
`docs/generated/`. `--engine BIN` troca somente o executável C++
local confiável usado para obter a ajuda. Os protocolos da CLI
continuam rodando a partir do checkout.

Os guias [de operações de cena](AGENT-SURFACE.md), [de segurança](../SECURITY.md),
[de contribuição](../CONTRIBUTING.md) e a [matriz dos requisitos](REQUIREMENTS.md)
distinguem uso seguro, efeitos e lacunas. Referência descoberta não é
atestado de paridade entre CLI, JSON-RPC e MCP.
