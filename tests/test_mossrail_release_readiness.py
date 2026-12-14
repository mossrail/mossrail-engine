"""Regression gate for the specified scope and non-executable proof data."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/mossrail_release_readiness.py"
SPEC = "MOSSRAIL_SPECIFICATION.md"
LEDGER = "docs/REQUIREMENTS.json"
target = json.loads((ROOT / LEDGER).read_text())
claims = []
for row in target["requirements"]:
    if row["status"] == "complete":
        claims.extend(c["evidence"] for c in row["acceptance"])
assert claims

def run(root, *extra, status=0, diagnostic=None):
    proc = subprocess.run([sys.executable, TOOL, "--workspace", root, *extra],
                          capture_output=True, text=True, timeout=10, check=False)
    assert proc.returncode == status, (proc.returncode, proc.stderr, proc.stdout)
    if diagnostic:
        assert json.loads(proc.stderr)["diagnostic"]["code"] == diagnostic
    return json.loads(proc.stdout) if proc.stdout else None

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    for name in {SPEC, LEDGER, *claims}:
        f = root / name
        f.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, f)
    okay = run(root)
    assert okay["target_complete"] == target["completion_target"]["complete"]
    assert okay["acceptance_target"] == 65
    strict = run(root, "--require-complete", status=0 if okay["ready"] else 3)
    assert strict == okay

    def write(path, data):
        path.write_text(json.dumps(data))
    ledger = root / LEDGER
    copy = json.loads(ledger.read_text())
    copy["completion_target"]["ids"][0] = 99
    write(ledger, copy)
    run(root, status=2, diagnostic="MR_READY_TARGET")
    copy = json.loads((ROOT / LEDGER).read_text())
    copy["completion_target"]["complete"] += 1
    write(ledger, copy)
    run(root, status=2, diagnostic="MR_READY_COUNTERS")

    spec = root / SPEC
    spec.write_bytes(spec.read_bytes() + b"\n")
    copy = json.loads((ROOT / LEDGER).read_text())
    copy["specification_sha256"] = hashlib.sha256(spec.read_bytes()).hexdigest()
    write(ledger, copy)
    run(root, status=2, diagnostic="MR_READY_SPEC")
    shutil.copyfile(ROOT / SPEC, spec)
    shutil.copyfile(ROOT / LEDGER, ledger)

    legacy_claim = next(p for p in claims if "programs" in json.loads((root / p).read_bytes()))
    proof = root / legacy_claim
    pristine = proof.read_bytes()
    record = json.loads(pristine)
    record["section"] = 76
    write(proof, record)
    run(root, status=2, diagnostic="MR_READY_EVIDENCE")
    record = json.loads(pristine)
    record["programs"][0]["exit"] = 1
    write(proof, record)
    run(root, status=2, diagnostic="MR_READY_EVIDENCE")

    # An approval receipt describes commands; it never delegates execution.
    record = json.loads(pristine)
    marker = root / "unexpected-command-run"
    record["programs"][0]["argv"] = ["touch", str(marker)]
    write(proof, record)
    assert run(root)["ready"] == okay["ready"]
    assert not marker.exists()
    proof.unlink()
    proof.symlink_to(ROOT / legacy_claim)
    run(root, status=2, diagnostic="MR_READY_EVIDENCE")

print("release readiness: frozen 65-topic scope, specification stamp, counters, criterion validation, inert proof and symlink rejection")
