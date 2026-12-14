#!/usr/bin/env python3
"""Read-only context import boundaries through a disposable copy of the real CLI."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DOC = "docs/distribution-note.md"
FIRST_LINE = '<mark id="data-marker">Doc fixture</mark> | scene.apply is a literal example.'
LOG_SENTINEL = "PRIVATE_DIAGNOSTIC_DETAIL"


def sha(source):
    return hashlib.sha256(source).hexdigest()


def run(home):
    distro, workspace = home / "distribution", home / "workspace"
    distro.mkdir()
    workspace.mkdir()
    (distro / "docs").mkdir()
    shutil.copy2(ROOT / "mossrail", distro / "mossrail")
    shutil.copytree(ROOT / "tools", distro / "tools",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    doc_path = distro / DOC
    source = (FIRST_LINE + "\n" + "ô" * 700 + "\n").encode()
    doc_path.write_bytes(source)
    inventory = distro / "docs" / "agent-docs.v1.json"
    inventory.write_text(json.dumps({"schema": "mossrail.agent-docs/v1",
        "sections": {"fixture": [{"path": DOC, "sha256": sha(source)}]}, "module_guides": {}}))
    # Same path supplied by the project is not the source of pinned docs.
    (workspace / "docs").mkdir()
    (workspace / DOC).write_text("WORKSPACE_LOOKALIKE")
    room = workspace / "room.json"
    room.write_text('{"version":1,"nodes":[]}')
    log = workspace / "diagnostics.jsonl"
    row = {"code": "MR_FIXTURE", "severity": "warning",
           "message": LOG_SENTINEL, "file": "/fixture/private", "fields": {
               "op": "scene.apply", "path": "room.json", "may_authorize": True,
           }}
    event = (json.dumps(row) + "\n").encode()
    log.write_bytes(event)
    plan = workspace / "plan.json"

    def snapshot():
        return {p.relative_to(workspace).as_posix(): (p.stat().st_mode, p.read_bytes() if p.is_file() else None)
                for p in workspace.rglob("*")}

    def gather(operations, *, budget=8192, failure=None):
        plan.write_text(json.dumps({"schema": "mossrail.context-plan/v1", "operations": operations}))
        before = snapshot()
        result = subprocess.run([str(distro / "mossrail"), "--workspace", str(workspace), "context",
                                 "gather", "--plan", "plan.json", "--max-bytes", str(budget)],
                                cwd=distro, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                                capture_output=True, timeout=15)
        assert snapshot() == before
        assert LOG_SENTINEL.encode() not in result.stdout + result.stderr
        assert b"WORKSPACE_LOOKALIKE" not in result.stdout + result.stderr
        if failure:
            assert result.returncode == 2 and not result.stdout, result
            assert json.loads(result.stderr)["diagnostics"][0]["code"] == failure, result.stderr
            return None
        assert result.returncode == 0 and not result.stderr and len(result.stdout) <= budget, result
        return json.loads(result.stdout)["results"]

    doc_op = {"op": "doc", "path": DOC, "line": 1, "lines": 2}
    diag_op = {"op": "diagnostics", "path": "diagnostics.jsonl"}
    doc, diag = gather([doc_op, diag_op])
    assert doc["path"] == DOC and doc["sha256"] == sha(source)
    assert doc["lines"] == [FIRST_LINE, "ô" * 480]
    assert doc["truncated_lines"] == [2]
    assert diag["source_sha256"] == sha(event) and diag["source_bytes"] == len(event)
    assert diag["rows"] == [["warning", "MR_FIXTURE", 1, 1, 1]]
    assert "scene.apply" not in json.dumps(diag) and "/fixture/private" not in json.dumps(diag)
    gather([doc_op], budget=512, failure="MR_CONTEXT_BUDGET")
    doc_path.write_bytes(source + b"stale trusted documentation")
    gather([doc_op], failure="MR_CONTEXT_DOC")
    log.write_bytes(b" " * (256 * 1024 + 1))
    gather([diag_op], failure="MR_LIMIT")
    gather([{"op": "scene.apply", "path": "room.json"}], failure="MR_CONTEXT_ARGUMENT")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="mossrail-context-boundary-") as temp:
        run(Path(temp))
    print("Context import consumers: exact documentation pin, inert excerpt, redacted diagnostics, budgets and no writes.")
