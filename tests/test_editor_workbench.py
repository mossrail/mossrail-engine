#!/usr/bin/env python3
"""Run the integrated editor workbench through its actual standalone HTML."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine", type=Path, default=ROOT/"build/engine")
    p.add_argument("--web-build", type=Path, required=True)
    p.add_argument("--chromium", default=os.environ.get("CHROMIUM"))
    a = p.parse_args()
    if not a.chromium or not (a.web_build/"index.html").is_file():
        p.error("Provide Chromium and a verified Ronda Neon portable build.")
    env = dict(os.environ, CHROMIUM=a.chromium)
    editor="tools/scene-editor.html"
    commands = [
        ("embed", [sys.executable,"tools/embed_editor_workbench.py","--check"]),
        ("workspace", ["node","tests/test_mossrail_editor_workspace.cjs",editor]),
        ("commands", ["node","tests/test_editor_command_workbench.cjs",editor]),
        ("edits", ["node","tests/scene_editor_multiselect.cjs",editor,a.engine.resolve()]),
        ("game_and_recovery", ["node","tests/test_editor_game_view.cjs",a.web_build.resolve()]),
        ("editor_visual", ["node","tools/mossrail_ui_visual_quality.cjs","--editor",editor,"--self-test"])
    ]
    checks=[]
    for name, command in commands:
        print(f"editor workbench: {name}",file=sys.stderr,flush=True)
        try:
            r=subprocess.run([str(v) for v in command],cwd=ROOT,env=env,timeout=260,
                             capture_output=True,check=False,text=True)
        except subprocess.TimeoutExpired:
            print(f"{name}: timed out in local Chromium",file=sys.stderr)
            return 1
        if r.returncode!=0:
            print(f"{name}: {r.returncode}\n"+(r.stdout+r.stderr)[-9000:],file=sys.stderr)
            return 1
        line=r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ''
        try:observed=json.loads(line)
        except ValueError:observed={"summary":line[:256]} if line else {}
        checks.append({"check":name,"ok":True,"observed":observed,"log_sha256":sha256(r.stdout.encode()).hexdigest()})
    print(json.dumps({"schema":"mossrail.editor-workbench-proof/v1","ok":True,
                      "checks":checks,"html_sha256":sha256((ROOT/editor).read_bytes()).hexdigest(),
                      "physical_phone_or_monitor":False,"art_regenerated":False},sort_keys=True,ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
