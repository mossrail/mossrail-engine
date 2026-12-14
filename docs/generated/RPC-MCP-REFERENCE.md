# Referência executável JSON-RPC e MCP

Gerada dos servidores locais reais sobre stdio. Só documenta métodos e ferramentas implementados nesta revisão. Não usa rede nem chama ações mutáveis para gerar esta página.

[Esquemas completos em JSON](RPC-MCP-REFERENCE.json) · [Como regenerar](../GERAR-REFERENCIA-AGENTES.md)

JSON-RPC 2.0, protocolo Mossrail 1.0: no máximo 524288 bytes por mensagem e 16 pedidos em lote. O MCP negocia `2025-11-25`.

## JSON-RPC

`./mossrail --workspace PROJETO rpc` inicia em leitura. Para autorizar escrita local nesses métodos, o operador deve acrescentar `--allow-write`. `scene.apply` em dry-run é não mutável. Veja [revisão, erros e efeitos](../AGENT-SURFACE.md).

| Método | Efeito anunciado | Obrigatórios | Aceitos |
| --- | --- | --- | --- |
| `mossrail.capabilities` | `read` | nenhum | nenhum |
| `npc.apply_action` | `read` | `request` | `request` |
| `npc.plan` | `read` | `request` | `request` |
| `scene.apply` | `write` | `path`, `expected_revision`, `operations` | `path`, `expected_revision`, `operations`, `actor`, `dry_run` |
| `scene.audit` | `read` | `path`, `expected_revision` | `path`, `expected_revision`, `limit`, `offset` |
| `scene.diff` | `read` | `path`, `base_revision`, `expected_revision` | `path`, `base_revision`, `expected_revision`, `contains`, `kind`, `fields`, `limit`, `offset` |
| `scene.ecs_plan` | `read` | `path`, `snapshot`, `expected_revision` | `path`, `snapshot`, `expected_revision` |
| `scene.history` | `read` | `path` | `path`, `limit`, `offset` |
| `scene.inspect` | `read` | `path` | `path` |
| `scene.physics_preview` | `read` | `path`, `expected_revision`, `probe` | `path`, `expected_revision`, `probe` |
| `scene.query` | `read` | `path` | `path`, `contains`, `parent`, `roots`, `has`, `fields`, `limit`, `offset`, `expected_revision` |
| `scene.revert` | `write` | `path`, `expected_revision`, `transaction` | `path`, `expected_revision`, `transaction`, `actor` |
| `scene.validate` | `read` | `path` | `path` |
| `scene.watch` | `read` | `path`, `after_revision` | `path`, `after_revision`, `timeout_ms` |

## MCP

`./mossrail --workspace PROJETO mcp` anuncia a superfície somente leitura; `mcp --allow-write` anuncia a superfície de escrita autorizada. Execute `initialize`, depois `notifications/initialized` e `tools/list`.

### Somente leitura

| Ferramenta | Somente leitura | Descrição |
| --- | --- | --- |
| `npc_plan` | sim | Compute a bounded deterministic Boolean NPC plan from declarative facts, without execution or file writes. |
| `npc_apply_action` | sim | Predict one declared action against refreshed facts; no world or file writes. |
| `mossrail_capabilities` | sim | Discover the current local scene commands, field limits, and protocol. |
| `scene_inspect` | sim | Get a compact scene summary and its exact SHA-256 revision, without embedded art. |
| `scene_query` | sim | Filter and page nodes; returns only selected fields (no art blobs). |
| `scene_validate` | sim | Check the native version-1 scene graph and its node-keyed sprite/track references. |
| `scene_plan` | sim | Validate a scene edit plan without writing any project file. |
| `scene_ecs_plan` | sim | Preview local transform and parent edits from an ECS authoring snapshot; never writes the scene. |
| `scene_physics_preview` | sim | Replay one native rigid-2d probe against this exact scene revision; never writes. |
| `scene_diff` | sim | Compare a retained revision to the current scene; returns paged node changes without embedded media. |
| `scene_watch` | sim | Wait up to five seconds for the current scene bytes to change after a revision. |
| `scene_audit` | sim | Read-only scene journal verification: retained snapshot hashes, history gaps, tip mismatch and pending status. |
| `scene_history` | sim | List compact committed receipts and whether interrupted work is pending. |

### Escrita opt-in

| Ferramenta | Somente leitura | Descrição |
| --- | --- | --- |
| `npc_plan` | sim | Compute a bounded deterministic Boolean NPC plan from declarative facts, without execution or file writes. |
| `npc_apply_action` | sim | Predict one declared action against refreshed facts; no world or file writes. |
| `mossrail_capabilities` | sim | Discover the current local scene commands, field limits, and protocol. |
| `scene_inspect` | sim | Get a compact scene summary and its exact SHA-256 revision, without embedded art. |
| `scene_query` | sim | Filter and page nodes; returns only selected fields (no art blobs). |
| `scene_validate` | sim | Check the native version-1 scene graph and its node-keyed sprite/track references. |
| `scene_apply` | não | Validate a batch of scene edits; requires exact scene revision. Use dry_run first. |
| `scene_ecs_plan` | sim | Preview local transform and parent edits from an ECS authoring snapshot; never writes the scene. |
| `scene_physics_preview` | sim | Replay one native rigid-2d probe against this exact scene revision; never writes. |
| `scene_diff` | sim | Compare a retained revision to the current scene; returns paged node changes without embedded media. |
| `scene_watch` | sim | Wait up to five seconds for the current scene bytes to change after a revision. |
| `scene_audit` | sim | Read-only scene journal verification: retained snapshot hashes, history gaps, tip mismatch and pending status. |
| `scene_history` | sim | List compact committed receipts and whether interrupted work is pending. |
| `scene_revert` | não | Restore one committed change if its exact result is still current. This creates a new receipt. |

