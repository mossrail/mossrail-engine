# Reproducible, dependency-checked scene bundle

```sh
python3 tools/scene_bundle.py --root . --scene fixtures/workshop/kiln.scene.json --out /tmp/kiln.zip
python3 -B tests/scene_bundle.py
```

The command packages the static dependency closure audited by the [scene dependency graph](SCENE-DEPENDENCIES.md). It preserves paths relative to `--root`, including the scene itself. Use the default `--kind scene` for directed stages or `--kind studio` for raster compositions. The output directory must already exist and must have no symbolic links in its path. Use a trusted destination directory (do not grant unrelated users write access). The ZIP is a portable source handoff, not an engine binary, installer, or signed release.

On success the command returns exit 0 and a JSON receipt with `schema: mossrail.scene-bundle/v1`, `ok`, `scene`, `files`, `bytes`, and the archive's `sha256`. The first ZIP member, `.mossrail-bundle.json`, contains a sorted list of exact asset paths, sizes and SHA-256 hashes, and the scene kind. Unchanged input bytes, paths, kind and scene produce byte-identical ZIPs independently of input mtime, output filename, or creation time. ZIP members are stored uncompressed with fixed timestamp and regular-file mode.

Before linking the fully written archive into its final path, the command reopens each graph node through anchored project descriptors, rejects symbolic links, hard links and special files, and recomputes size and SHA-256 while streaming each node into the archive. Any changed or failed read aborts publication. The command removes its temporary file on handled errors, and never replaces a pre-existing output, including a symlink. Exit 1 includes a structured error; an incomplete dependency graph includes the auditor's findings. An unsafe or mutable workspace is not sandboxed by this tool.

The underlying scanner's budgets apply. Stage playback based on a separate gameplay project is explicitly rejected because only its manifest is audited; silently producing an incomplete package would be wrong. Runtime-discovered assets, arbitrary scripts, install/sign/publish steps, caches and user-supplied ZIP extraction are outside this command. Run the native loader on a trusted extracted archive to verify semantic/runtime compatibility.
