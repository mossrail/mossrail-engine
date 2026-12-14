# Verify or extract a Mossrail scene bundle

The verifier accepts the canonical, stored ZIPs produced by [scene_bundle](SCENE-BUNDLE.md), not arbitrary ZIP formats.

```sh
python3 tools/scene_bundle_verify.py --in /tmp/kiln.zip
python3 tools/scene_bundle_verify.py --in /tmp/kiln.zip --extract /tmp/new-kiln-project
python3 -B tests/scene_bundle_verify.py
```

Without `--extract`, verification reads the archive without creating an output. Exit 0 returns a `mossrail.scene-bundle-verification/v1` receipt with the entry scene, document kind, number of files, total asset bytes, and whether extraction ran. Exit 1 returns a structured error. Exit 2 is reserved for incorrect command syntax.

The scanner cross-checks the actual central directory and all local headers, requires one canonical manifest followed by the exact listed audited files in order, and verifies each member's CRC, exact size and SHA-256. It rejects duplicate names, case-folding collisions (including parent directories), file-versus-directory conflicts, traversal, absolute paths, hidden/private paths, symbolic links and special entries. It refuses compressed members, split/Zip64 archives, trailing data, unaccounted gaps between records, ZIP comments and extra fields. Before parsing, it bounds the archive and directory lengths and checks the actual number of central records. Additional limits are 1,024 asset files, 2 MiB of manifest data, 64 MiB per asset, and 128 MiB of total asset bytes. The validator streams asset content, rather than holding entire assets in memory.

On Linux with libc/filesystem support for no-replace `renameat2`, extraction stages private files inside a new sibling directory and promotes that directory only after the archive has passed re-verification. Existing paths are never replaced, even targets created during extraction. Handled failures remove the staging directory. Verification also works on POSIX platforms where the underlying descriptor operations are supported; other platforms do not get a weaker extraction fallback. Use an output parent that is already present and trusted. Extraction copies project bytes but does not preserve source ownership/timestamps, run imported code, grant execute permissions, or launch the engine.

These checks demonstrate byte consistency with the package's own manifest, not publisher authenticity, a durable snapshot under adversarial concurrent filesystem changes, or general asset safety. A caller needing authenticity must compare the archive SHA-256 with a separately trusted receipt. The verifier is not a deployment or publication command.
