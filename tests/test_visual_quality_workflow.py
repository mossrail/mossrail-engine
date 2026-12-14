#!/usr/bin/env python3
"""Integrated local visual quality gate for native scenes, UI and Web output."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine", type=Path, default=ROOT / "build/engine")
    p.add_argument("--web-build", type=Path, required=True)
    p.add_argument("--chromium", default=os.environ.get("CHROMIUM"))
    a = p.parse_args()
    engine, build = a.engine.resolve(), a.web_build.resolve()
    if not engine.is_file() or not (build / "index.html").is_file():
        p.error("Provide an engine executable and a verified portable Web build.")
    if not a.chromium:
        p.error("Provide a Chromium executable through --chromium or CHROMIUM.")
    python = sys.executable
    commands = [
        ("reference-frames", (python, "tests/test_mossrail_visual_diff.py", engine)),
        ("scene-contracts", (python, "tests/test_mossrail_scene_visual_quality.py", engine)),
        ("editor-ui", ("node", "tools/mossrail_ui_visual_quality.cjs", "--chromium", a.chromium, "--self-test")),
        ("shader-preflight", (python, "tests/test_mossrail_shader_quality.py")),
        ("linux-chromium-parity", (python, "tests/test_visual_platforms.py", "--engine", engine,
                                  "--build", build, "--chromium", a.chromium)),
    ]
    results = []
    env = dict(os.environ, CHROMIUM=a.chromium)
    for name, command in commands:
        print(f"visual quality: {name}", file=sys.stderr, flush=True)
        try:
            result = subprocess.run([str(v) for v in command], cwd=ROOT, env=env, capture_output=True,
                                    timeout=300 if name == "editor-ui" else 150, check=False)
        except subprocess.TimeoutExpired:
            print(f"{name}: local gate timed out", file=sys.stderr)
            return 1
        if result.returncode != 0:
            sys.stderr.write(f"{name} failed ({result.returncode})\n")
            sys.stderr.write((result.stdout + result.stderr)[-8000:].decode("utf-8", errors="replace"))
            return 1
        tail = result.stdout.decode("utf-8", errors="replace").strip()
        # Some gates emit JSON and others emit a bounded test log.
        report = {}
        for line in (tail, tail.splitlines()[-1] if tail else ""):
            try:
                report = json.loads(line)
                break
            except ValueError:
                continue
        results.append({"check": name, "ok": True,
                        "stdout_sha256": hashlib.sha256(result.stdout).hexdigest(),
                        "observed": report})
    print(json.dumps({"schema": "mossrail.visual-quality-workflow/v1", "ok": True,
                      "checks": results, "limitations": [
                          "touch and safe area emulated; no physical mobile device tested",
                          "shader preflight is OpenGL ES validation, not an engine shader renderer",
                          "authored visual contracts and fixtures, not an automatic aesthetic score",
                      ]}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
