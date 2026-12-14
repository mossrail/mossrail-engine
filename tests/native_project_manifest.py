"""Native validation and replay through Kit format and old standalone entries."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demos/portable/ronda-neon"


def toml_value(value):
    if isinstance(value, dict):
        return "{" + ", ".join(json.dumps(k) + " = " + toml_value(v) for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(map(toml_value, value)) + "]"
    return json.dumps(value, ensure_ascii=False)


def main(engine):
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        project = shutil.copytree(DEMO, root / "game")
        source = project / "project.json"
        metadata = project / "mossrail.toml"

        def cli(binary, *args, error=None):
            out = subprocess.run([binary, *map(str, args)], capture_output=True, text=True, timeout=20)
            assert out.returncode == (1 if error else 0), (args, out.stdout, out.stderr)
            if error:
                assert error in out.stderr, (args, error, out.stderr)
            return out.stdout

        def validate(path, error=None):
            return cli(engine, "--validate", path, error=error)

        def replay(path, label):
            destination = root / label
            cli(engine, "--project", path, "--frames", 200, "--input", project / "input.json",
                "--headless", 1, "--ecs", 1, "--out", destination)
            return [(destination / name).read_bytes() for name in ("telemetry.json", "world.ecs.json")]

        baseline = replay(project, "legacy-dir")
        assert json.loads(baseline[0])["frames"][-1]["goal"]
        cli(ROOT / "mossrail", "--workspace", project, "project", "migrate", "--id", "ronda-neon")
        original = metadata.read_text()
        assert replay(metadata, "kit-manifest") == replay(project, "kit-dir") == baseline
        assert validate(source).strip() == "valid"

        data = json.loads(source.read_text())
        content = "\n".join(f"{k} = {toml_value(v)}" for k, v in data.items()) + "\n"
        old_toml = project / "project.toml"
        old_toml.write_text(content)
        assert replay(old_toml, "legacy-toml") == baseline
        source_bytes = source.read_bytes()
        source.unlink()
        metadata.unlink()
        assert replay(project, "legacy-toml-dir") == baseline
        source.write_bytes(source_bytes)
        metadata.write_text(original)
        nested = project / "scenes/game.toml"
        nested.write_text(content)
        metadata.write_text(original.replace('entry = "project.json"', 'entry = "scenes/game.toml"'))
        source.write_text("{}")  # the directory must not silently prefer project.json
        assert replay(project, "nested-toml") == baseline
        source.write_bytes(source_bytes)
        metadata.write_text(original)

        def with_entry(entry):
            metadata.write_text(original.replace('entry = "project.json"', "entry = " + json.dumps(entry)))

        for unsafe in ("/etc/passwd", "../project.json", "scenes/../game.json", "scenes//game.json",
                       "scenes/.hidden/game.json", "settings/game\\evil.json", "data/c:\\target.json",
                       "scenes/\u0000.json", "scenes/credentials.json", "bad.json", "scenes/game.txt"):
            with_entry(unsafe)
            validate(project, "MR_PROJECT_")
        with_entry("settings/missing.json")
        validate(project, "MR_PROJECT_PATH")
        outside = root / "outside.json"
        outside.write_bytes(source_bytes)
        link = project / "settings/link.json"
        link.symlink_to(outside)
        with_entry("settings/link.json")
        validate(metadata, "MR_PROJECT_PATH")
        link.unlink()
        os.link(outside, link)
        validate(metadata, "MR_PROJECT_PATH")
        link.unlink()
        os.mkfifo(link)
        validate(metadata, "MR_PROJECT_PATH")
        link.unlink()
        (project / "settings/alias").symlink_to(root, target_is_directory=True)
        with_entry("settings/alias/outside.json")
        validate(project, "MR_PROJECT_PATH")
        (root / "aliased-root").symlink_to(project, target_is_directory=True)
        metadata.write_text(original)
        validate(root / "aliased-root", "MR_PROJECT_PATH")

        source.write_text(json.dumps({**data, "sprites": {**data["sprites"], "keeper": "sprites/outside.json"}}))
        (project / "sprites/outside.json").symlink_to(root / "outside.json")
        validate(project, "MR_PROJECT_PATH")
        source.write_bytes(source_bytes)
        metadata.unlink()
        metadata.symlink_to(root / "dangling.toml")
        validate(project, "MR_PROJECT_PATH")  # a broken manifest cannot trigger legacy fallback
        metadata.unlink()
        for bad in (original + 'entry = "project.json"\n', original + "unknown = true\n",
                    original.replace("/v1", "/v2"), original.replace("ronda-neon", "CAPS"),
                    original.replace('["music", "sfx", "sprites"]', '["music", "music"]')):
            assert bad != original
            metadata.write_text(bad)
            validate(project, "MR_PROJECT_MANIFEST")
        metadata.write_text("#" * 17000)
        validate(project, "MR_PROJECT_LIMIT")
        assert validate(source).strip() == "valid"  # explicit old inputs bypass manifest processing
    print("Native project manifest: Kit v1 migrated replay, direct or directory entry, nested TOML, unchanged legacy JSON/TOML, unsafe paths and fail-closed metadata.")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
