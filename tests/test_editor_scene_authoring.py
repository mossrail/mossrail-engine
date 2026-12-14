#!/usr/bin/env python3
"""Run authoring checks in order against the same self-contained editor."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "tools/scene-editor.html"

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium", default=os.environ.get("CHROMIUM"))
    parser.add_argument("--engine", type=Path, default=ROOT/"build/engine")
    args = parser.parse_args()
    if not args.chromium or not args.engine.is_file():
        parser.error("Provide a local Chromium and the native engine.")
    engine = str(args.engine.resolve())
    html = str(HTML)
    before = digest(HTML)
    checks = [
        ("embed", [sys.executable, "tools/embed_editor_workbench.py", "--check"]),
        ("gizmos_and_pivots", ["node", "tests/test_editor_scene_gizmos.cjs", html, engine]),
        ("snapping", ["node", "tests/scene_editor_snap.cjs", html, engine]),
        ("alignment_group_prefab", ["node", "tests/test_editor_scene_arrange.cjs"]),
        ("selection_and_locking", ["node", "tests/editor_scene_selection.cjs", html, engine]),
        ("geometry", ["node", "tests/test_mossrail_editor_scene_geometry.cjs"]),
        ("terrain2d", ["node", "tests/test_mossrail_editor_scene_terrain.cjs", "--require-integrated"]),
        ("colliders_and_effects", ["node", "tests/test_editor_scene_effects.cjs", html, engine]),
    ]
    env = dict(os.environ, CHROMIUM=args.chromium, OFICINA_CHROMIUM=args.chromium)
    observed=[]
    for name, command in checks:
        print(f"scene authoring: {name}", file=sys.stderr, flush=True)
        try:
            result = subprocess.run(command,cwd=ROOT,env=env,text=True,capture_output=True,timeout=150)
        except subprocess.TimeoutExpired:
            print(f"{name}: local Chromium timed out", file=sys.stderr)
            return 1
        if result.returncode:
            print((result.stdout+result.stderr)[-10000:],file=sys.stderr)
            return 1
        observed.append({"check":name,"ok":True,"summary":result.stdout.strip()[-1200:],
                         "log_sha256":hashlib.sha256(result.stdout.encode()).hexdigest()})
    if before!=digest(HTML):
        print("The editor changed while running these checks; rerun on a frozen input.",file=sys.stderr)
        return 1
    print(json.dumps({"schema":"mossrail.editor-scene-authoring/v1","ok":True,
                      "html_sha256":before,"engine_sha256":digest(args.engine),
                      "physical_device":False,"art_regenerated":False,"checks":observed},
                     ensure_ascii=False,sort_keys=True))
    return 0
if __name__ == "__main__":
    sys.exit(main())
