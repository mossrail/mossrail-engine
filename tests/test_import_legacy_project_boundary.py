#!/usr/bin/env python3
"""Actual native validation and replay through legacy project entry points."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from native_project_manifest import DEMO, toml_value

ROOT = Path(__file__).resolve().parents[1]


def main(binary):
    with tempfile.TemporaryDirectory(prefix="mossrail-legacy-source-") as directory:
        base = Path(directory)
        project = shutil.copytree(DEMO, base / "project")
        path = project / "project.json"
        original = path.read_bytes()
        document = json.loads(original)

        def invoke(*args):
            return subprocess.run([binary, *map(str, args)], capture_output=True, timeout=20)

        def verify(source):
            result = invoke("--validate", source)
            assert result.returncode == 0 and result.stdout.strip() == b"valid", result.stderr

        def replay(source, label):
            out = base / label
            result = invoke("--project", source, "--frames", 200, "--input", project / "input.json",
                            "--headless", 1, "--ecs", 1, "--out", out)
            assert result.returncode == 0, result.stderr
            return ((out / "telemetry.json").read_bytes(), (out / "world.ecs.json").read_bytes())

        def refuse(source):
            out = base / "nothing-written"
            for args in (("--validate", source), ("--project", source, "--frames", 1,
                         "--headless", 1, "--out", out)):
                result = invoke(*args)
                assert result.returncode == 1 and b"MR_PROJECT_PATH" in result.stderr, result
                assert not out.exists()

        before = replay(path, "baseline")
        assert json.loads(before[0])["frames"][-1]["goal"]
        adjusted = {**document, "sprites": {**document["sprites"],
                    "keeper": "./sprites/./keeper.json"}}
        path.write_text(json.dumps(adjusted))
        assert replay(project, "legacy-dir") == before

        # The fixture repeats a real valid sprite; only its file alias changes.
        sprite = project / "sprites/keeper.json"
        replica = base / "replica.json"
        replica.write_bytes(sprite.read_bytes())
        alias = project / "sprites/linked.json"
        linked_doc = {**document, "sprites": {**document["sprites"], "keeper":"sprites/linked.json"}}
        path.write_text(json.dumps(linked_doc))
        alias.symlink_to(replica)
        refuse(path)
        alias.unlink()
        alias.hardlink_to(replica)
        refuse(path)
        alias.unlink()
        shutil.copyfile(replica, alias)
        assert replay(path, "regular-copy") == before

        toml = project / "project.toml"
        toml.write_text("\n".join(f"{key} = {toml_value(value)}" for key, value in document.items())+"\n")
        path.unlink()
        assert replay(project, "fallback-toml") == before
        verify(toml)

        # An implicit file selected by the directory is not caller-selected.
        # Present but disallowed JSON must not silently switch to valid TOML.
        standalone = base / "standalone.json"
        standalone.write_bytes(original)
        path.symlink_to(standalone)
        refuse(project)
        verify(toml)
        path.unlink()
        path.write_bytes(original)
        assert replay(project, "regular-json") == before
    print("Legacy Project CLI: regular JSON/TOML and harmless dot components preserve 200-frame/ECS output; aliased files are denied, with no writes or implicit format switch.")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "build/engine").resolve())
