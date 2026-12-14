# Módulos canônicos da Mossrail

A estrutura lógica do tópico 70 aponta para a implementação existente:
um módulo tem um caminho previsível de descoberta, mesmo quando seus
arquivos de implementação permanecem em pastas legadas. Os descritores
não copiam o código, não mudam caminhos de build, não carregam plugins
e não executam comandos.

| Namespace | Descritor | Caminho de implementação ou de integração |
|---|---|---|
| Engine | [engine](../engine/module.json) | [ECS tipado](../core/runtime_ecs.hpp), [ECS refletido](../core/ecs.cpp), [projetos](../parsers/project.cpp) |
| Runtime | [runtime](../runtime/module.json) | [Loop nativo](../core/run.cpp), [cena](../core/scene.cpp), [bridge portátil](../tools/portable_runtime/bridge.cpp) |
| Editor | [editor](../editor/module.json) | [Editor 2D](../tools/scene-editor.html), [render de cena](../author/scene_visual.cpp) |
| Agente | [agent](../agent/module.json) | [CLI/RPC](../tools/mossrail_agent.py), [transações de cena](../tools/mossrail_document.py), [índice](../tools/mossrail_project_index.py) |
| MCP | [mcp](../mcp/module.json) | [Launcher local](../mcp/serve), [adaptador stdio](../tools/mossrail_mcp.py) |
| SDK | [sdk](../sdk/module.json) | [Schema de operações](../schemas/agent-scene-operations.schema.json), [API ECS no checkout](../core/ecs.hpp) |
| Gameplay | [gameplay](../gameplay/module.json) | [Campanha](../game/campaign.cpp), [grafo nativo](../game/visual_graph.cpp), [quest/inventário](../tools/gameplay-quest-inventory.js) |
| Importadores | [importers](../importers/module.json) | [Assets](../author/asset.cpp), [PNG](../author/png.cpp), [glTF](../author/gltf_import.cpp) |
| Exportadores | [exporters](../exporters/module.json) | [Artefatos nativos](../graphics/export.cpp), [exportação de jogos](../tools/export_game.py) |
| Plugins | [plugins](../plugins/module.json) | Reservado; [escopo e fronteiras](../SECURITY.md), não um carregador |
| Pacotes | [packages](../packages/module.json) | [Criar bundle](../tools/scene_bundle.py), [verificar/extrair](../tools/scene_bundle_verify.py), [lock de projeto](../tools/mossrail_project_kit.py) |
| Exemplos | [examples](../examples/module.json) | [Catálogo de pilotos](../demos/README.md), [Ronda Neon](../demos/portable/ronda-neon/project.json) |
| Benchmarks | [benchmarks](../benchmarks/module.json) | [Runner nativo](../tools/native_benchmark.py), [oráculos versionados](../fixtures/native-benchmark-v1.json) |
| Scripts | [scripts](../scripts/module.json) | [Checagem da estrutura](../scripts/check-engine-layout), [instalação](../install.sh), [recibo de aceitação](../tools/mossrail_acceptance_evidence.py), [fonte para entrega](../tools/source_release.py) |

Cada `module.json` é um documento de descoberta: `namespace` identifica a
pasta, `maturity` descreve o estado do módulo, `paths` lista arquivos
reais relativos à raiz, `entrypoints` informa como ler ou chamar a
implementação, e `limits` registra o que fica fora do escopo. As
instruções em `usage` são texto para leitura humana e não comandos para
um leitor executar. Um módulo `reserved` tem documentação de escopo,
não uma implementação fingida. A presença física de uma pasta não
equivale à entrega de todas as funcionalidades dos outros capítulos.
