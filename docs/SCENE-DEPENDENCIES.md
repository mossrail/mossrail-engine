# Scene dependency audit (v1)

This POSIX, Python 3 standard-library command reads a scene and its supported authored dependencies without starting the runtime or modifying the project. It is intended for external agents and CI. No model, network request, asset renderer, or third-party decoder runs.

```sh
python3 tools/scene_dependencies.py --root . --scene fixtures/workshop/kiln.scene.json
python3 tools/scene_dependencies.py --root . --kind studio --scene cover.scene.json --summary
python3 -B tests/scene_dependencies.py
```

Use the default kind (`scene`) for a directed Stage and `--kind studio` for a Studio raster composition. The report format is `mossrail.scene-dependencies/v1`. Read `ok` and the process exit code: 0 for a complete audit with no findings, 1 for findings/budget exhaustion, 2 for bad command syntax. `summary` records graph node/edge counts, input bytes, counted errors and `truncated`. `--summary` omits the graph arrays but retains diagnostics. Node records contain a project-relative path, role kind, exact byte length and byte-level SHA-256. Edge records contain a source, RFC 6901 pointer, target and role kind. Missing files on valid edges are not nodes. `resolved_from` indicates when a pointer belongs to an external prefab, but resolves relative to the consuming Stage as in the runtime.

| Input kind | Known file references |
|---|---|
| Directed Stage | Layers, actors, prefab files and declared prefab rigs, structural families, audio track/zone/cue files, fonts, dialogue interfaces, workshop world/input, replay project manifest/input |
| Studio | Base image, layer artwork and stencils, interface |
| Rig | Sibling ancestor, sprite catalog |
| Interface | Bitmap font, images and skin files |
| Bitmap font | PNG atlas |
| Workshop world | Tile atlas, decals, player sprite and optional rig |

A path must consist of visible NFC POSIX components, no links, absolute path, traversal, Windows separator, URL, or sensitive filename. The auditor reads and hashes regular, single-linked files through anchored descriptors, and checks whether an opened file changed during its read. It reports missing paths, cycles in file references and prefab inheritance, unknown local prefab IDs, same-path incompatible roles, and distinct **referenced** paths with the same case-folded key. It does not search for an alternate casing. Limits: 32-deep dependency chains, 1,024 nodes, 4,096 edges, 2 MiB per parsed document, 64 MiB per opaque target, and 128 MiB aggregate attempted file bytes. Use the respective `--max-nodes`, `--max-edges` and `--max-bytes` flags to lower the latter limits.

This is a conservative reference audit, not full content validation, execution, a snapshot under concurrent editing, watch mode, or a hot-reloader. Declared prefab and composition variants may be reported even when unused. A gameplay project directory resolves to `project.json` or `project.toml`; its internal graph is explicitly not audited. The graph excludes arbitrary metadata, sprite provenance claims, dynamic script references and other scene/document formats. PNG and RIFF/WAVE are checked only for their container signatures; unparsed leaves are hashed, not semantically verified. Follow the audit with the appropriate native loader and playable acceptance tests.
