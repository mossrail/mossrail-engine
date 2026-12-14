#!/usr/bin/env python3
"""End-to-end production workflow exercised against Mossrail evidence."""
import csv
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools/mossrail_production.py"
REAL = ROOT / "fixtures/production/mossrail.json"


def raw(root, *args, plan="production.json", status=0):
    p = subprocess.run([sys.executable, CLI, "--workspace", root, "--plan", plan, *args],
                       capture_output=True, text=True, check=False, timeout=25)
    assert p.returncode == status, (args, p.returncode, p.stdout, p.stderr)
    return p.stdout or p.stderr


def run(root, *args, **kwargs):
    return json.loads(raw(root, *args, **kwargs))


with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    original = json.loads(REAL.read_bytes())
    paths = {t for task in original["tasks"] for t in task["files"]}
    paths.update(row["path"] for kind in ("tests", "assets", "scenes") for row in original[kind])
    paths.update(("docs/REQUIREMENTS.json", "MOSSRAIL_SPECIFICATION.md"))
    for name in paths:
        d = root / name
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, d)
    plan = root / "production.json"
    shutil.copyfile(REAL, plan)

    initial = run(root, "status")
    assert initial["project"] == "mossrail" and initial["progress"]["done"] == 2
    assert initial["progress"]["total"] == 5
    assert {x["id"] for x in initial["milestones"]} == {"base", "gameplay"}
    assert initial["quality"]["tests"] == {"pass": 2, "fail": 1, "pending": 1}
    assert initial["open_regressions"] == ["inventory-capacity"]
    assert initial["open_records"]["risk"] == ["native-gameplay-risk"]
    assert initial["dependency_waits"] == [{"id": "verify-campaign", "waiting_for": ["recover-reward"]}]
    assert run(root, "trace")["ok"]

    # Validate then make a real transition. Failed transitions never edit the plan.
    before = plan.read_bytes()
    args = ["transition", "--task", "observe-structure", "--status", "done", "--expect", initial["revision"]]
    draft = run(root, *args)
    assert not draft["written"] and plan.read_bytes() == before
    performed = run(root, *args, "--apply")
    assert performed["written"] and performed["after_revision"] == draft["after_revision"]
    current = run(root, "status")
    assert current["progress"]["done"] == 3 and current["revision"] == draft["after_revision"]
    assert run(root, *args, "--apply", status=3)["diagnostic"]["code"] == "MR_PROD_REVISION"
    state_now = plan.read_bytes()
    run(root, "transition", "--task", "recover-reward", "--status", "done", "--expect",
        current["revision"], "--apply", status=2)
    assert plan.read_bytes() == state_now

    # Export real data for an external work tracker, then preview a proposal without applying it.
    out = raw(root, "export")
    assert out == raw(root, "export")
    rows = list(csv.DictReader(io.StringIO(raw(root, "export", "--format", "csv"))))
    assert any("structure" in value for row in rows for value in row.values() if value)
    candidate = json.loads(state_now)
    candidate["tasks"][2]["title"] = "Proposta externa: conferir vínculos"
    (root / "proposal.json").write_text(json.dumps(candidate))
    envelope = root / "external.json"
    envelope.write_text(raw(root, "export", plan="proposal.json"))
    preview = run(root, "preview", "external.json")
    assert "observe-structure" in json.dumps(preview) and plan.read_bytes() == state_now
    forged = json.loads(envelope.read_text())
    forged["sha256"] = "f" * 64
    envelope.write_text(json.dumps(forged))
    run(root, "preview", "external.json", status=2)
    assert plan.read_bytes() == state_now

    # Hash drift in real evidence is traced to affected work, not silently accepted.
    path = root / "docs/evidence/BYOA-12-ENGINE-STRUCTURE.json"
    path.write_bytes(path.read_bytes() + b"\n")
    drift = run(root, "trace", status=1)
    assert not drift["ok"] and "structure" in json.dumps(drift)
    assert run(root, "transition", "--task", "observe-structure", "--status", "done", "--expect",
               current["revision"], "--apply", status=2)["diagnostic"]["code"] == "MR_PROD_TRACE"
    assert plan.read_bytes() == state_now

print("production workflow: real roadmap, 5 tasks, quality/risk/regression, trace, JSON/CSV exchange, dry-run, stale writes and evidence drift")
