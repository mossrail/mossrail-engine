#!/usr/bin/env python3
"""Exercise in-place migration of a real portable project and read-only lock checks."""
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "build" / "engine"
DEMO = ROOT / "demos/portable/ronda-neon"
SPEC = (ROOT / "MOSSRAIL_SPECIFICATION.md").read_text()
SECTION = SPEC.split("## 71. Estrutura dos jogos\n", 1)[1].split("## ", 1)[0]
TOP_PATHS = re.findall(r"^[├└]── (\S+)", SECTION, re.M)
assert len(TOP_PATHS) == 23, TOP_PATHS
DESIGN_PATHS = ("game_design.md", "art_direction.md", "technical_design.md", "narrative.md", "requirements.json")
ASSET_PATHS = ("sprites", "textures", "models", "materials", "shaders", "animations", "audio", "fonts", "cinematics")


def normative_layout(project):
    for path in TOP_PATHS:
        observed = (project / path).is_dir() if path.endswith("/") else (project / path).is_file()
        assert observed, path
    for path in DESIGN_PATHS:
        assert (project / "design" / path).is_file(), path
    for path in ASSET_PATHS:
        assert (project / "assets" / path).is_dir(), path



def capture(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


def call(project, *args, rc=0):
    result = subprocess.run([ROOT / "mossrail", "--workspace", project, "project", *args],
                            capture_output=True, check=False, timeout=12)
    assert result.returncode == rc, (args, result.returncode, result.stdout, result.stderr)
    return json.loads(result.stdout or result.stderr)


with tempfile.TemporaryDirectory() as sandbox:
    sandbox = Path(sandbox)
    project = shutil.copytree(DEMO, sandbox / "ronda")
    original = capture(project)
    result = call(project, "migrate", "--id", "ronda-neon")
    assert result["files"] == len(original) + 8 and result["status"] == "migrated", result
    assert all(capture(project)[p] == digest for p, digest in original.items())
    normative_layout(project)
    assert call(project, "check", "--strict")["status"] == "verified"
    fixed = (project / "mossrail.lock").read_bytes()
    subprocess.run([ENGINE, "--validate", project / "project.json", "--input", project / "input.json"],
                   check=True, capture_output=True, timeout=15)
    call(project, "migrate", "--id", "second", rc=2)
    call(project, "seal")
    assert (project / "mossrail.lock").read_bytes() == fixed
    shutil.copytree(project, sandbox / "moved")
    assert call(sandbox / "moved", "check")["ok"]

    # A new project copies only sealed source bytes, not generated outputs.
    (project / "builds/cache.bin").write_bytes(b"build-only")
    (project / ".env").write_text("exclude")
    clone = sandbox / "new-game"
    clone.mkdir()
    initialized = call(clone, "init", "--id", "new-game", "--source", project)
    assert initialized["status"] == "initialized" and initialized["seed_project_id"] == "ronda-neon"
    assert not (clone / ".env").exists() and not (clone / "builds/cache.bin").exists()
    assert all(capture(clone)[p] == digest for p, digest in original.items())
    normative_layout(clone)
    assert call(clone, "check", "--strict")["project_id"] == "new-game"
    call(clone, "init", "--id", "second", "--source", project, rc=2)
    run = sandbox / "initialized-run"
    subprocess.run([ENGINE, "--project", clone / "mossrail.toml", "--input", clone / "input.json",
                    "--frames", "200", "--headless", "1", "--out", run],
                   capture_output=True, check=True, timeout=30)
    assert json.loads((run / "telemetry.json").read_text())["frames"][-1]["goal"]
    docs = clone / "design/narrative.md"
    docs.unlink()
    call(clone, "seal")
    assert call(clone, "check")["ok"]
    assert call(clone, "check", "--strict", rc=2)["diagnostics"][0]["code"] == "MR_PROJECT_LAYOUT"

    (project / "assets/new.txt").write_text("new")
    (project / "input.json").unlink()
    (project / "sfx/coin.json").write_text("{}")
    (project / "builds/output.txt").write_text("excluded")
    (project / "assets/.env").write_text("excluded")
    empty = sandbox / "drift-refused"
    empty.mkdir()
    rejected = call(empty, "init", "--id", "drift", "--source", project, rc=2)
    assert rejected["diagnostics"][0]["code"] == "MR_PROJECT_SEED_DRIFT"
    assert list(empty.iterdir()) == []
    report = call(project, "check", rc=3)
    assert report["differences"] == {"added": ["assets/new.txt"], "removed": ["input.json"],
                                     "changed": ["sfx/coin.json"]}, report
    assert (project / "mossrail.lock").read_bytes() == fixed
    call(project, "seal")
    assert call(project, "check")["ok"]

    path = project / "assets/new.txt"
    path.unlink()
    path.symlink_to(sandbox / "moved/input.json")
    assert call(project, "check", rc=2)["diagnostics"][0]["code"] == "MR_PROJECT_SOURCE"
    path.unlink()
    os.link(sandbox / "moved/input.json", path)
    assert call(project, "check", rc=2)["diagnostics"][0]["code"] == "MR_PROJECT_SOURCE"
    path.unlink()
    (project / "assets/case.txt").write_text("")
    (project / "assets/CASE.txt").write_text("")
    assert call(project, "check", rc=2)["diagnostics"][0]["code"] == "MR_PROJECT_PATH"
    (project / "assets/CASE.txt").unlink()
    call(project, "seal")
    (project / "mossrail.lock").write_text('{"schema":1,"schema":2}')
    assert call(project, "check", rc=2)["diagnostics"][0]["code"].startswith("MR_PROJECT_")
    assert call(project, "seal")["ok"]
    assert call(project, "check")["ok"]

    incomplete = shutil.copytree(DEMO, sandbox / "incomplete")
    (incomplete / "sprites/linked.txt").symlink_to(project / "input.json")
    call(incomplete, "migrate", "--id", "broken", rc=2)
    assert not (incomplete / "mossrail.toml").exists() and not (incomplete / "assets").exists()
    with_docs = shutil.copytree(DEMO, sandbox / "with-docs")
    (with_docs / "README.md").write_text("Custom readme; preserve me.")
    (with_docs / "design").mkdir()
    (with_docs / "design/art_direction.md").write_text("Custom art direction; preserve me.")
    call(with_docs, "migrate", "--id", "with-docs")
    assert (with_docs / "README.md").read_text() == "Custom readme; preserve me."
    assert (with_docs / "design/art_direction.md").read_text() == "Custom art direction; preserve me."

    bad = shutil.copytree(DEMO, sandbox / "bad")
    assert call(bad, "migrate", "--id", "bad", "--entry", "../outside.json", rc=2)["ok"] is False
    assert capture(bad) == original

print("project kit: real migration, sealed seed initialization, native play, strict layout, lock drift and unsafe-source rejection passed")
