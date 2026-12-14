"""Host acceptance for fresh locally built Ronda Neon (do not pass downloaded executables)."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_architecture_build import run
from mossrail_document import Fault
from portable_runtime import run as replay

RONDA = "demos/portable/ronda-neon"
EDITOR = "tools/scene-editor.html"


def acceptance(package, engine):
    relative = package.relative_to(ROOT).as_posix()
    if not relative.startswith("build-arch75/"):
        raise ValueError("Pass only the local trusted output under build-arch75/.")
    spec = {"schema": "mossrail.architecture-build/v1", "build": relative,
            "project": RONDA + "/project.json", "input": RONDA + "/input.json", "editor": EDITOR}
    inspection = run(ROOT, spec)
    assert inspection["ok"] and not inspection["executes_artifacts"]
    with tempfile.TemporaryDirectory(prefix="mossrail-arch75-reject-") as tmp:
        tmp = Path(tmp)
        for rel in (spec["project"], spec["input"], EDITOR):
            (tmp / rel).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(ROOT / rel, tmp / rel)
        package_copy = tmp / "package"
        shutil.copytree(package, package_copy)
        original = package_copy / "index.html"
        original.write_bytes(original.read_bytes() + b"\n")
        try:
            run(tmp, dict(spec, build="package"))
        except Fault as exc:
            assert exc.data["code"] == "MR_ARCH_BUILD", exc.data
        else:
            raise AssertionError("Unpinned HTML was accepted.")
    wasm_imports = json.loads(subprocess.check_output(
        ["node", "-e", r"""
const fs=require('node:fs');
const html=fs.readFileSync(process.argv[1],'utf8');
const data=html.match(/<script id="oficina-wasm" type="application\/octet-stream">([A-Za-z0-9+/=]+)<\/script>/)[1];
const wasm=new WebAssembly.Module(Buffer.from(data,'base64'));
console.log(JSON.stringify(WebAssembly.Module.imports(wasm)));
""", str(package / "index.html")], text=True, timeout=15))
    allowed = {"proc_exit", "fd_write", "fd_close", "fd_seek", "fd_fdstat_get"}
    assert all(row["module"] == "wasi_snapshot_preview1" and row["kind"] == "function"
               and row["name"] in allowed for row in wasm_imports), wasm_imports
    checks = replay(argparse.Namespace(build=package, engine=engine,
                          project=ROOT / spec["project"], input=ROOT / spec["input"],
                          frames=200, screenshot=None))
    assert checks["goal"] and all(checks[k] == 200 for k in
                                  ("states_exact", "rgba_exact", "pcm_blocks_exact")), checks
    editor = subprocess.run(["node", "tests/test_editor_game_view.cjs", str(package)], cwd=ROOT,
                            timeout=120, text=True, stdout=subprocess.PIPE, check=True)
    game_view = json.loads(editor.stdout.splitlines()[-1])
    assert all(game_view[k] for k in ("actual_wasm", "offline", "unchanged_scene", "reset")), game_view
    print(json.dumps({"inspection": inspection, "wasm_imports": wasm_imports,
                      "replay": checks, "editor": game_view},
                     ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", required=True, type=Path)
    parser.add_argument("--engine", default=ROOT / "build/engine", type=Path)
    args = parser.parse_args()
    if not os.environ.get("CHROMIUM"):
        parser.error("Set CHROMIUM to the trusted local installation.")
    acceptance(args.build.resolve(), args.engine.resolve())
