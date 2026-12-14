#!/usr/bin/env python3
"""Produce a deterministic Oficina source archive from owned project directories."""
import argparse
import gzip
import hashlib
import io
import os
from pathlib import Path
import re
import stat
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DIRECTORIES = (
    "agents", "audio", "author", "cli", "core", "demos", "docs", "evidence", "fixtures",
    "game", "games", "graphics", "navigation", "parsers", "physics", "schemas", "templates",
    "tests", "third_party", "tools", ".github/workflows",
    "agent", "benchmarks", "editor", "engine", "examples", "exporters", "gameplay",
    "importers", "mcp", "packages", "plugins", "runtime", "scripts", "sdk",
)
SKIP_SUFFIX = {".apk", ".aab", ".keystore", ".jks", ".p12", ".pem", ".key", ".o", ".pyc", ".env"}
SKIP_DIR = {"build", "node_modules", "__pycache__", ".godot", ".git", ".gradle"}
TOP = {".gitignore", "LICENSE", "Makefile", "install.sh", "mossrail", "llms.txt"}
RELEASE_ROOT = "pixel-engine-oficina"


def sources():
    def eligible(path):
        if path.suffix.lower() in SKIP_SUFFIX or path.name.startswith(".env"):
            return False
        return True

    def walk(directory):
        for path in sorted(directory.iterdir()):
            if path.name in SKIP_DIR or path.name.startswith("."):
                continue
            if path.is_symlink():
                raise ValueError(f"unexpected symlink: {path.relative_to(ROOT)}")
            if path.is_dir():
                yield from walk(path)
            elif path.is_file() and eligible(path):
                yield path

    for path in ROOT.iterdir():
        if path.name in TOP or path.suffix in {".json", ".md"} and not path.name.startswith("."):
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"not a regular source: {path.name}")
            yield path
    for name in DIRECTORIES:
        path = ROOT / name
        if any(p.is_symlink() for p in (path, path.parent)):
            raise ValueError(f"not a regular directory: {name}")
        if path.is_dir():
            yield from walk(path)


def add(archive, name, data, mode):
    info = tarfile.TarInfo(f"{RELEASE_ROOT}/{name}")
    info.size = len(data)
    info.mode = mode
    archive.addfile(info, io.BytesIO(data))


def package(output):
    if output.is_relative_to(ROOT):
        raise ValueError("write source archives outside the engine root")
    files = sorted(sources(), key=lambda p:p.relative_to(ROOT).as_posix())
    entries = []
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as stream:
            temp = Path(stream.name)
            with gzip.GzipFile(fileobj=stream, mode="wb", filename="", mtime=0, compresslevel=9) as compressed:
                with tarfile.open(mode="w|", fileobj=compressed, format=tarfile.PAX_FORMAT) as archive:
                    for path in files:
                        name = path.relative_to(ROOT).as_posix()
                        if re.search(r"[\x00-\x1f\x7f\\]", name):
                            raise ValueError("invalid characters in release path")
                        data = path.read_bytes()
                        mode = 0o755 if path.stat().st_mode & stat.S_IXUSR else 0o644
                        add(archive, name, data, mode)
                        entries.append(f"{hashlib.sha256(data).hexdigest()}  {name}\n")
                    add(archive, "OFICINA-MANIFEST.sha256", "".join(entries).encode(), 0o644)
        os.replace(temp, output)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
    return hashlib.sha256(output.read_bytes()).hexdigest(), len(entries)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sha, files = package(args.output.resolve())
    print(f"{sha}  {args.output} ({files} files)")


if __name__ == "__main__":
    main()
