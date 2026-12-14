# Catálogo local de contratos da Mossrail · v1

O [catálogo v1](../schemas/interface-catalog.v1.json) associa comandos
reais a 18 contratos JSON de entrada e saída. Cada registro nomeia o
arquivo local (`file` em `schemas/`), a identidade do recurso
(`schema_id`) e, se houver, um seletor JSON Pointer (`selector`).
Os schemas usam o Draft 2020-12. As URNs são identificadores, não URLs
de Internet; registre os recursos **locais** no validador. Para o
contrato de operações existente, a URN do catálogo funciona como alias.

| Área | Contratos e uso |
|---|---|
| Grafo de autoria | [scene-graph](../schemas/scene-graph.v1.schema.json): documento de nós, transformação local e colisor estático 2D; saída resolvida pelo motor. `visual` e outros dados de edição podem coexistir, mas não são interpretados pelo contrato do grafo. |
| Operações | [agent-scene-operations](../schemas/agent-scene-operations.schema.json): plano declarativo de 1–256 operações. Use os IDs de nó e a revisão retornados pelo agente. |
| Entradas do jogo | [native-input](../schemas/native-input.v1.schema.json): evento com índice de quadro e conjunto de teclas entre esquerda/direita/cima/baixo/pulo/interação. O arquivo nativo não carrega um campo de versão próprio; a versão está na identidade do contrato. |
| Telemetria | [native-telemetry](../schemas/native-telemetry.v1.schema.json): saída de `--headless 1`, incluindo entidades, eventos, colisões, ocupação de áreas e metadados opcionais de retomada. Não é o contrato da captura renderizada ou de outro runtime. |
| Ferramentas locais | [agent-protocol](../schemas/agent-protocol.v1.schema.json): parâmetros dos métodos RPC atuais e equivalentes MCP, envelopes de sucessos/erros, payload MCP e resultados tipados de inspect/validate/dry-run também retornados pela CLI. |

## Caminho curto e seguro

1. Execute `build/engine scene-graph resolve SCENE.json` para validar a
   hierarquia e ler as matrizes mundiais `[a,b,c,d,tx,ty]`. A existência,
   unicidade e ausência de ciclos dos pais são verificações do motor.
2. Use `./mossrail --workspace JOGO inspect SCENE.json` para obter a revisão
   SHA-256 exata dos bytes. Valide os dados com
   `./mossrail --workspace JOGO validate SCENE.json`.
3. Se precisar propor uma alteração, monte operações declarativas e use
   `./mossrail --workspace JOGO scene apply SCENE.json --expected-revision SHA256 --ops OPS.json --dry-run`.
   A revisão é comparada antes de qualquer edição; não troque conflitos
   por alterações cegas. Estes comandos do catálogo são rotas documentadas,
   não programas fornecidos por dados nem autorização para escrever.

Os campos `path` e `snapshot` nas operações de agente são relativos ao
workspace escolhido na abertura. O servidor exclui componentes vazios,
ocultos, de ponto ou de subida, usa `/` como separador, verifica limites
em bytes e resolve os arquivos sem seguir links simbólicos. Os schemas
validam a estrutura, não acessam o sistema de arquivos e não podem atestar
que um recurso existe, que não é um link ou que corresponde à revisão.

## Transportes locais

- **JSON-RPC:** `./mossrail --workspace JOGO rpc`. Uma chamada UTF-8 por
  linha, sem JSON quebrado em várias linhas, e uma resposta por chamada
  ou lote. Use parâmetros nomeados; o limite é 512 KiB por linha e 16
  chamadas no lote. A forma canônica do catálogo descreve chamadas com
  `id`, não notificações: o servidor ignora notificações sem
  produzir efeitos persistentes. Compare `id` entre envio e resposta.
- **MCP:** `./mossrail --workspace JOGO mcp`, stdio, protocolo
  `2025-11-25`, adaptador só de ferramentas. Envie `initialize`, depois
  `notifications/initialized`, use `tools/list` para descobrir a
  disponibilidade da sessão e então `tools/call`. Sem lotes MCP. Use
  `structuredContent` e `isError`; o mesmo conteúdo vem como JSON na
  entrada de texto.
- Os schemas MCP descrevem a união das ferramentas dos dois modos.
  No modo padrão somente leitura, edições ficam restritas à prévia
  `scene_plan`; `scene_apply` e `scene_revert` exigem a sessão de
  escrita explícita. Respeite `tools/list` e as permissões do workspace.
  Não há endpoint de rede nem promessa de conformidade para outros
  recursos do MCP.
- Respostas RPC genéricas atestam o envelope e não toda a semântica dos
  módulos delegados. Requests GOAP e provas de física também respeitam
  limites e validações dos seus subsistemas. O esquema canônico pode
  ser mais estrito que a tolerância do parser, por exemplo para campos
  extras no envelope.

## Limites que exigem validação no motor

JSON Schema não executa a composição espacial, não prova sobreposição
geométrica, não confronta histórias de revisões, e não impõe invariantes
de continuidade entre quadros. O motor verifica ordem estrita dos eventos
de entrada, forma dos IDs em UTF-8, parentesco, colisor mundial e
semântica dos comandos. Compare cada quadro com `start_frame + índice`
(ou com o índice se `start_frame` não existir), além de conferir o total
contra `frame_count`. O schema não substitui permissões nem a decisão
de seguir uma operação.

## Gate reproduzível

```sh
make -j2
python3 tests/test_mossrail_interface_catalog.py build/engine
```

O gate necessita de Python com `jsonschema` e suporte Draft 2020-12;
o runtime e as ferramentas normais não dependem desse pacote. A prova
registra schemas e refs locais, valida as saídas de CLI e do motor,
executa 200 quadros em Ronda Neon e uma retomada nativa, percorre o
lifecycle RPC/MCP sem editar a cena e testa rejeições. Os casos de ciclo
e ordem de quadros mostram propositalmente onde um JSON pode ter a forma
correta e ainda ser rejeitado pelo runtime.
