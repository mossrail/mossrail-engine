#!/usr/bin/env python3
"""Exercise the local launcher and fail closed on invalid catalog references."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/mossrail_engine_layout.py"


def run(*args, status=0, diagnostic=None):
    p = subprocess.run([str(arg) for arg in args], capture_output=True, text=True,
                       check=False, timeout=15)
    assert p.returncode == status, (args, p.stdout, p.stderr)
    result = json.loads(p.stdout if status == 0 else p.stderr)
    if diagnostic:
        assert result["diagnostic"] == diagnostic, result
    return result


def write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


catalog = run(ROOT / "scripts/check-engine-layout")
assert {"runtime", "agent", "plugins", "scripts"} <= {m["namespace"] for m in catalog["modules"]}
assert run(ROOT / "scripts/check-engine-layout", "--namespace", "mcp")["selected"] == "mcp"
run(ROOT / "scripts/check-engine-layout", "--namespace", "nonexistent", status=2,
    diagnostic="MR_LAYOUT_UNKNOWN")

for guide in ("CONTRIBUTING.md", "SECURITY.md", "docs/ENGINE-LAYOUT.md"):
    path = ROOT / guide
    body = path.read_text(encoding="utf-8")
    for link in re.findall(r"\]\(([^)\s]+)\)", body):
        if "://" not in link and not link.startswith(("#", "mailto:")):
            target = (path.parent / link.split("#", 1)[0]).resolve()
            assert target.is_relative_to(ROOT) and target.exists(), (guide, link)

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / "runtime").mkdir()
    (root / "runtime/loop.cpp").write_text("int frame_id() { return 1; }\n")
    index = root / "engine.layout.json"
    marker = root / "unwanted-execution"
    module = {"namespace": "runtime", "paths": ["runtime/loop.cpp"],
              "descriptor": "runtime/module.json"}
    descriptor = {"namespace": "runtime", "paths": module["paths"], "maturity": "partial",
                  "limits": ["Fixture, not a real runtime."],
                  "entrypoints": [{"path": "runtime/loop.cpp", "kind": "command",
                                   "usage": f"touch {marker}"}]}
    write(index, {"schema": "mossrail.engine-layout/v1", "modules": [module]})
    write(root / module["descriptor"], descriptor)
    args = [sys.executable, TOOL, "--workspace", root]
    assert run(*args)["module_count"] == 1
    assert not marker.exists()  # usage is inert documentation, not a command proposal
    altered = dict(descriptor, paths=["runtime/missing.cpp"])
    write(root / module["descriptor"], altered)
    run(*args, status=2, diagnostic="MR_LAYOUT_DRIFT")
    write(root / module["descriptor"], descriptor)
    path = root / "runtime/loop.cpp"
    path.unlink()
    path.symlink_to(ROOT / "core/scene.cpp")
    run(*args, status=2, diagnostic="MR_LAYOUT_REFERENCE")
    write(index, {"schema": "mossrail.engine-layout/v1",
                  "modules": [dict(module, paths=["../out-of-workspace"])]})
    run(*args, status=2, diagnostic="MR_LAYOUT_REFERENCE")

print("engine layout CLI: namespaces, local guide links, descriptor drift, inert usage and unsafe paths")
