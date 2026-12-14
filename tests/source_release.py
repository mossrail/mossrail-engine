#!/usr/bin/env python3
"""Tests source packaging through its public CLI and checks the contents."""
from pathlib import Path
import hashlib
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools/source_release.py"


def run(dest, **kwargs):
    return subprocess.run([sys.executable, CLI, dest], capture_output=True, text=True, **kwargs)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        a, b = root / "a.tar.gz", root / "b.tar.gz"
        run(a, check=True)
        run(b, check=True)
        assert a.read_bytes() == b.read_bytes(), "same source must produce identical archives"
        with tarfile.open(a) as archive:
            index = archive.getnames()
            prefix = "pixel-engine-oficina/"
            manifest = archive.extractfile(prefix + "OFICINA-MANIFEST.sha256").read().decode()
            assert len(index) == len(set(index))
            for name in ("Makefile", "navigation/grid.cpp", ".github/workflows/oficina-quality.yml",
                         "third_party/nlohmann/json.hpp", "tools/benchmark_nav.py"):
                assert prefix + name in index, name
            for name in index:
                assert prefix == name[:len(prefix)]
                assert all(part not in {"..", "__pycache__", ".godot", ".git", ".gradle"} for part in name.split("/"))
                assert not name.startswith(prefix + "build/")
            assert len(manifest.splitlines()) + 1 == len(index)
            for line in manifest.splitlines():
                digest, filename = line.split("  ", 1)
                assert hashlib.sha256(archive.extractfile(prefix + filename).read()).hexdigest() == digest
        assert run(ROOT / "should-not-write.tar.gz").returncode != 0
        print(f"source-release: {len(index)-1} files verified, identical archives")
if __name__ == "__main__":
    main()
