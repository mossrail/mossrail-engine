# Asset inventory and provenance v1

A local, read-only CLI and Python API for indexing an asset directory by stable project-relative path, format category, SHA-256 and byte size. No model, account, network access, decoders, converters, or external Python packages.

```sh
python3 tools/asset_inventory.py scan --root /absolute/game --limit 40
python3 tools/asset_inventory.py scan --root /absolute/game --kind image --prefix assets/sprites --limit 20
python3 tools/asset_inventory.py verify --root /absolute/game --limit 25
```

The default scan scope is `assets/`; `--scope` selects a different project-relative directory. `verify` requires the `mossrail.assets.json` manifest by default. To name a different project-relative file, use `--manifest` explicitly. `scan` does not load the manifest unless requested with `--manifest`; if loaded, it checks declarations but does not require every file to be declared. `verify` checks every inventoried file has a provenance record, its SHA-256 matches, and every declared record names a scanned asset. This validates declarations; it cannot prove authorship, identity, license status, or source authenticity independently. Check those separately before distribution.

Each provenance record specifies `path`, `sha256`, `origin`, `license`, and `credit`. Origins: `authored`, `generated`, `licensed`, `user-supplied`, `derived`. Generated, licensed, and derived records also require a nonempty `source` string. `source` and optional `notes` are metadata only: never resolve, execute, or fetch them. Use an SPDX identifier or a project license reference, for example `CC0-1.0` or `LicenseRef-UserSupplied`. Contract: [provenance JSON Schema](../schemas/mossrail.assets.v1.schema.json); runtime adds path, NFC, duplicate-key, case-collision, and scope checks.

### Machine output

A single compact JSON object with `schema: "mossrail.asset-inventory/v1"`. Top-level `counts` describes the scan, `complete` indicates whether any branches or files were skipped due to an error, `assets` is ordered by Unicode path, `duplicates` groups identical hashes, and `diagnostics` holds stable `code`, `severity`, `path`, `message` fields. An integrity failure can still return a complete scan. CLI exit codes: 0 clean, 1 completed with issues, 2 invocation/scoping/parsing/budget failure (a single `error` without asset rows). These status codes do not classify harmless hidden/credential-like files as issues; excluded paths are intentionally outside inventory. `--help` prints command help.

- `--limit` ranges 0–1024 (default 128), `--offset` moves each list's slice, and `pagination.totals` gives pre-page lengths. Use `--limit 0` for counts and status only.
- `--kind`, `--prefix` and `--sha256` filter returned asset rows, not the validation or discovered counts. Use `--sha256 HASH` to inspect members of a duplicate group. Duplicate rows returned by the CLI contain a hash and count, not an unbounded list of paths.
- Python callers can import `inventory(root, scope="assets", manifest=None, ...)`; it returns the complete bounded result with paths in duplicate groups. `InventoryError` reports fatal failures. It is deliberately separate from rendering or mutation commands.
- The basic signature check applies to common tagged containers (e.g. PNG, JPEG, WebP, WAV, Ogg, GLB). Labels on other formats are extension-based. This does **not** decode or certify the complete contents of a file.

### Boundaries

The scan opens project directories using filesystem descriptors and refuses symbolic links, hard-linked files, special files, invalid portable paths and detected cross-device subtrees. No external manifest, inclusive path globs, path interpolation or writes. Hidden entries, known credential filenames/suffixes, and the chosen manifest are skipped during discovery; this is not secret detection. Each file is streamed in at most 256 KiB blocks, with anchored before/after size, inode and timestamp checks. This is not an atomic filesystem snapshot or an OS-level sandbox; do not run it on a root controlled by a hostile concurrent local process. Linux / POSIX descriptor-based APIs are required; no Windows run was validated. Defaults: 16,384 encountered entries, nesting/relative components at most 32, 256 MiB/file, 2 GiB/scan; optional lower limits are available. Provenance manifest: at most 2 MiB. Whole-scan limits abort rather than report misleading clean partial results.

### Acceptance test

```sh
python3 tests/asset_inventory.py
```

The test exercises actual CLI subprocesses: deterministic output, pagination and hash lookup, mismatch/undeclared/missing assets, invalid manifest/source, directory escape, collision detection, symlink/hardlink/FIFO rejection, and byte/entry limits. Remaining #36 scope includes automatic reimport, actual format decoders, dependency graph across scenes, platform variants, asset conversion, packaging, streaming, and Git LFS; none are implied by this inventory.
