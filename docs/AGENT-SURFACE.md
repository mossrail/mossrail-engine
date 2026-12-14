# Mossrail agent surface · v1

Use your own agent. Nothing here requires a model, AI API key, account, editor session or network. From the unpacked source, run `make -j2` then `./mossrail --help`. Linux/POSIX and Python 3.9+ are required for this CLI; the existing native engine commands still work. The native executable is local, pinned when a session starts, and is the real scene-graph validator. Use `--engine /trusted/path/engine` for another build.

## Read and edit an editor scene

Use the version-1 **scene graph JSON** exported by the Mossrail Scene Editor. This is not the separate game Project, campaign, or 3D format.

```sh
./mossrail capabilities
./mossrail --workspace /work/game inspect scenes/lake.json
./mossrail --workspace /work/game query scenes/lake.json --has sprite --fields id,world --limit 10
./mossrail --workspace /work/game validate scenes/lake.json
```

The summary gives counts and the exact SHA-256 revision of the file. `query` returns stable source order, selected fields and `next_offset`; pass `--expected-revision SHA` on a later page to reject changes while paging. Filters: case-insensitive `--contains`, exact `--parent`, `--roots`, `--has sprite|motion|collider2d`. Fields: `id,parent,local,world,has_sprite,has_motion,collider2d,collider2d_world`. No sprite bytes are returned. The engine resolves the entire graph internally at this stage; selective results save tokens, not necessarily disk I/O.

Save an operation batch under the workspace, for example `ops.json`:

```json
[
  {"op":"add","id":"Checkpoint","local":{"position":[128,64]}},
  {"op":"set_local","id":"Checkpoint","local":{"rotation_degrees":15}}
]
```

```sh
./mossrail --workspace /work/game scene apply scenes/lake.json --expected-revision "$REV" --ops ops.json --dry-run
./mossrail --workspace /work/game scene apply scenes/lake.json --expected-revision "$REV" --ops ops.json --actor codex
./mossrail --workspace /work/game scene history scenes/lake.json
./mossrail --workspace /work/game scene revert scenes/lake.json "$TRANSACTION" --expected-revision "$NEW_REV" --actor codex
```

The [operation schema](../schemas/agent-scene-operations.schema.json) covers `add`, `set_local` (updates supplied fields), `set_collider2d` (replace or remove one static box), `reparent` (keeps local coordinates), `rename` (updates parent and node-keyed sprite/track references), and `remove` (use `cascade:true` explicitly if it has children). Dry-run never writes a scene, journal or directory. Commit only writes after every operation and the final scene graph/reference checks pass; the entire batch applies to one file or none does. Unknown data is generally preserved; only documented node-keyed references are rewritten. This is not an asset validator, full schema checker for every editor field, or arbitrary multi-file transaction service.

The journal saves the original bytes and a compact receipt with revision, operation count and an operator-supplied actor label. Revert validates the scene revision and the original snapshot hash, then restores exact bytes in a new transaction. Undo is linear for a scene; revert the latest applicable change first. Recovery completes an interrupted receipt if the scene already matches its recorded result, or clears an unapplied intent. Where an external change conflicts with a pending intent, operations fail rather than guess. Retention limit: 256 edits or 64 MiB of snapshots per scene. Make a backup before curating a journal; do not share it as part of a public project.

CLI returns JSON on stdout; errors are JSON diagnostics on stderr. Codes: exit 0 success, 2 invalid input, 3 conflict/busy, 4 I/O or native dependency failure. Stable labels include `MR_CONFLICT`, `MR_SCENE_GRAPH`, `MR_SCENE_REFERENCE`, `MR_PATH`, `MR_PERMISSION`, `MR_BUSY`, `MR_RECOVERY_CONFLICT`. Programmatically inspect the `code`, not message phrasing.

## Preview ECS edits in the editor format

Export the editor scene graph and run `build/engine ecs import-scene SCENE.json`
to get a world snapshot (or use the native ECS batch `scene` root field). Edit `Transform2D` and `Parent`, and save the response's
`world` object as a standalone workspace JSON file. Then:

```sh
./mossrail --workspace /work/game scene ecs-plan scenes/lake.json \
  --snapshot authoring-world.json --expected-revision "$REV" > plan.json
```

Read `operations` from the result and pass that array to the regular
`scene apply` command after review. The planner never writes, even when
used in write-enabled sessions. It ignores derived matrices and
runtime-only components, requires the exact original node ID set, and
only translates local transforms and parent changes. To add, remove or
rename nodes, use explicit scene operations. The returned `before` revision
must still match at commit. Use RPC `scene.ecs_plan` or MCP `scene_ecs_plan`
for the same operation. A native gameplay capture has no authoring IDs
and is not valid input for this planner.

## Automation transports

- `./mossrail --workspace /work/game rpc`: JSON-RPC 2.0, one UTF-8 JSON message per line. Methods `mossrail.capabilities`, `scene.inspect`, `scene.query`, `scene.validate`, `scene.apply`, `scene.ecs_plan`, `scene.physics_preview`, `scene.diff`, `scene.audit`, `scene.watch`, `scene.history`, `scene.revert`. Discovery returns accepted and mandatory named parameters. Batch of up to 16; not an atomic alternative to scene operations. No notifications write files. The default is read-only, including scene apply except when `dry_run:true`. Add `rpc --allow-write` only to a trusted local session. No sockets are opened.
- `./mossrail --workspace /work/game mcp`: optional tools-only stdio adapter for the [MCP 2025-11-25 lifecycle](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle), [transport](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) and [tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools). Configure the client's process command with an absolute path to `mossrail`, and arguments `["--workspace","/work/game","mcp"]`. Starts read-only (`scene_plan` is dry-run). With an explicit `mcp --allow-write`, tools include `scene_apply` and `scene_revert`. MCP does not need to be installed to use the CLI. Wire tests are included; this is not a certification for a specific Codex/Claude version.

### Guardrails

Workspace is pinned at process launch; requests cannot override it. Scene and operation inputs exclude absolute/traversal/hidden paths, symlinks, hardlinks and special files. File edits use descriptor-anchored paths, a cooperative per-scene lock, compare-and-swap by SHA-256 and durable atomic replacement. Imported JSON is consumed as data, never a shell command. No browser-required workflows. Inputs are bounded (8 MiB scene, 512 KiB RPC line, up to 256 operations, up to 100 result rows). The lock coordinates Mossrail writers; it cannot control non-cooperating processes or live browser editor saves. Use a trusted local filesystem. This is not a general-purpose OS process sandbox.

## Wider agent tooling

- [Semantic project index](mossrail_project_index.md): local CLI and Python session API.
- [Inventory, equipment and crafting](GAME-INVENTORY.md): offline Node CLI and Web library.
- [Composed quest/inventory gameplay](GAMEPLAY-QUEST-INVENTORY.md): atomic rewards and successful craft events.
- [Native localization](localization_native.md): engine CLI and C++ catalog.
- [Quest graphs](QUEST-GRAPH.md): offline Node CLI and Web reducer.
- [Boolean NPC planning](GAME-GOAP.md): `mossrail npc plan REQUEST.json` and `mossrail npc apply-action REQUEST.json`.
  In read-only RPC use `npc.plan` and `npc.apply_action`; in MCP use `npc_plan` and `npc_apply_action`.
  These take a `request` object, predict state, and never run the action or write the world.
- [Audited revision diffs and snapshot verification](SCENE-DIFF-AUDIT.md).

- Physics: [author one static collider per node and replay a native probe](SCENE-PHYSICS-PREVIEW.md).
- ECS: [native reflected World and snapshot CLI](ECS.md).
- Assets: [paginatable inventory and provenance verification](MOSSRAIL-ASSET-INVENTORY.md).
- Game QA: [evaluate versioned gameplay rules against native telemetry](GAMEPLAY-CHECK.md).
- Dependency graph: [authored Stage and Studio inputs](SCENE-DEPENDENCIES.md).
- Replay comparison: [versioned native telemetry comparison](REPLAY-COMPARE.md).
- Packaging: [audited scene bundle](SCENE-BUNDLE.md).
- Playtest analytics: [offline, opt-in aggregate](PLAYTEST-METRICS.md).
- Native gameplay inspection: [pixel visibility](VISUAL-PROBE.md), [loot sampling](LOOT-BALANCE.md), and [native regression benchmark](NATIVE-BENCHMARK.md).
- Capture: [render an exported editor scene with the native engine](../SCENE-VISUAL.md).
- Run `make test-tools` and `make test`. Coverage and outstanding work are in [the 75-topic ledger](REQUIREMENTS.md).

## Prova de circulação entre transportes

`python3 tests/test_mossrail_agent_workflow.py build/engine` roda numa cópia
temporária da Clareira. Um cliente stdio independente compara inspeção, duas
páginas com projeção de campos e dry-run entre CLI, JSON-RPC e MCP. O teste
aplica por MCP, compara o diff paginado nos três transportes, renderiza e
desfaz por JSON-RPC. A cena e o PNG restaurados devem reproduzir os bytes
originais. Usa o catálogo e o suporte de protocolo locais, não verifica
compatibilidade de distribuidores de agentes externos.

O teste também informa bytes de resposta e número de chamadas. O snapshot
bruto tem todo o payload (incluindo imagens); as três chamadas seletivas não
têm objetivo de reconstruí-lo. Essa comparação não mede tokens, latência,
custo nem uso em outras cenas ou agentes. O handshake do MCP é separado.

## Reference pinned to the running revision

`./mossrail docs index` emits the versioned documentation index.
`./mossrail docs index --check` verifies tracked bytes without writing.
See [the agent reference](REFERENCIA-AGENTES.md) for the generated command
list, contracts, side effects and recipes. Discovery reports only local
capabilities; the requirements ledger also describes unimplemented goals.
