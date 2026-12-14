#!/usr/bin/env python3
"""Local production roadmap, traceability, exchange and revision-checked task transitions."""
import argparse
from collections import Counter
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from asset_inventory import InventoryError, descend, file_fd, project_root
from mossrail_project_kit import write_atomic
from scene_dependencies import ref_path, strict_json
from mossrail_production_model import validate

MAX_PLAN = 512 * 1024
MAX_ENVELOPE = 1024 * 1024
SHA = re.compile(r"[a-f0-9]{64}")


class PlanError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require(condition, code, message):
    if not condition:
        raise PlanError(code, message)


def read(fd, name, limit=MAX_PLAN):
    with file_fd(fd, name) as (handle, st):
        require(0 < st.st_size <= limit, "MR_PROD_IO_BUDGET", "Metadata exceeds its byte budget or is empty.")
        with os.fdopen(os.dup(handle), "rb") as source:
            raw = source.read(limit + 1)
        require(len(raw) == st.st_size, "MR_PROD_FILE_CHANGED", "Plan changed during read.")
        return raw


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encoding(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode()


def read_metadata(workspace, path, limit=MAX_PLAN):
    *parents, name = ref_path(path)
    with project_root(workspace) as root, descend(root, parents) as folder:
        return read(folder, name, limit)


def summary(plan):
    tasks = {t["id"]: t for t in plan["tasks"]}
    results = {}
    for k in ("tests", "assets", "scenes"):
        results[k] = dict(Counter(row["status"] for row in plan[k]))
    open_regressions = [row["id"] for row in plan["regressions"] if row["status"] == "open"]
    pending_records = {k: [rec["id"] for rec in plan["records"]
                           if rec["kind"] == k and rec["status"] == "open"]
                       for k in ("decision", "issue", "risk")}
    milestones = []
    for milestone in plan["milestones"]:
        members = [t for t in tasks.values() if t["milestone"] == milestone["id"]]
        done = sum(t["status"] == "done" for t in members)
        milestones.append({"id": milestone["id"], "title": milestone["title"], "target": milestone["target"],
                           "task_total": len(members), "tasks_done": done, "status":
                           "done" if members and done == len(members) else
                           "blocked" if any(t["status"] == "blocked" for t in members) else
                           "active" if any(t["status"] in ("doing", "done") for t in members) else "todo"})
    return {"roadmap": plan["roadmap"], "milestones": milestones,
            "progress": {"done": sum(t["status"] == "done" for t in tasks.values()), "total": len(tasks),
                         "by_status": dict(Counter(t["status"] for t in tasks.values()))},
            "requirements_linked": sorted({req for t in tasks.values() for req in t["requirements"]}),
            "dependency_waits": [
                {"id": t["id"], "waiting_for": waiting}
                for t in tasks.values()
                if (waiting := [dep for dep in t["depends_on"] if tasks[dep]["status"] != "done"])
            ],
            "quality": results, "open_regressions": open_regressions, "open_records": pending_records}


def transition(workspace, path, expected, task, status, apply):
    require(SHA.fullmatch(expected), "MR_PROD_REVISION", "Expected lowercase SHA-256 of current file.")
    *parents, name = ref_path(path)
    require(name.endswith(".json"), "MR_PROD_PLAN_PATH", "Production manifests must be JSON.")
    with project_root(workspace) as root, descend(root, parents) as folder:
        lock = None
        try:
            if apply:
                lock = os.open("." + name + ".production.lock",
                               os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK,
                               0o600, dir_fd=folder)
                st = os.fstat(lock)
                import stat
                require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1, "MR_PROD_LOCK",
                        "Task transition lock is not a private file.")
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError as exc:
                    raise PlanError("MR_PROD_BUSY", "Another task transition is in progress.") from exc
            raw = read(folder, name)
            require(sha(raw) == expected, "MR_PROD_REVISION", "Production file changed. Read it again.")
            plan = validate(strict_json(raw))
            item = next((row for row in plan["tasks"] if row["id"] == task), None)
            require(item is not None, "MR_PROD_TASK", "Unknown task.")
            before = item["status"]
            item["status"] = status
            validate(plan)
            if status == "done":
                from mossrail_production_trace import verify
                checked = verify(workspace, plan)
                require(checked["ok"], "MR_PROD_TRACE", "Traceable evidence has errors. Run trace before closing the task.")
            data = raw if before == status else encoding(plan)
            require(len(data) <= MAX_PLAN, "MR_PROD_IO_BUDGET", "Plan exceeds 512 KiB.")
            result = {"task": task, "before": before, "after": status, "before_revision": expected,
                      "after_revision": sha(data), "written": bool(apply and before != status)}
            if result["written"]:
                require(read(folder, name) == raw, "MR_PROD_REVISION", "Production file changed during transition.")
                write_atomic(folder, name, data)
            return result
        finally:
            if lock is not None:
                os.close(lock)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workspace", type=Path, default=Path("."))
    p.add_argument("--plan", required=True, help="Path to JSON within workspace.")
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("validate")
    sub.add_parser("status")
    traces = sub.add_parser("trace")
    traces.add_argument("--require-git", action="store_true")
    exchange = sub.add_parser("export")
    exchange.add_argument("--format", choices=("json", "csv"), default="json")
    import_ = sub.add_parser("preview")
    import_.add_argument("envelope")
    task = sub.add_parser("transition")
    task.add_argument("--task", required=True)
    task.add_argument("--status", choices=("todo", "doing", "blocked", "done"), required=True)
    task.add_argument("--expect", required=True, help="SHA-256 of exact plan file bytes")
    task.add_argument("--apply", action="store_true")
    a = p.parse_args(argv)
    try:
        if a.action == "transition":
            data = transition(a.workspace, a.plan, a.expect, a.task, a.status, a.apply)
        else:
            raw = read_metadata(a.workspace, a.plan)
            plan = validate(strict_json(raw))
            if a.action == "trace":
                from mossrail_production_trace import verify
                data = verify(a.workspace, plan, require_git=a.require_git)
                print(encoding(data).decode(), end="")
                return 0 if data["ok"] else 1
            if a.action == "export":
                from mossrail_production_exchange import export_json, export_csv
                if a.format == "csv":
                    sys.stdout.write(export_csv(plan))
                    return 0
                data = export_json(plan)
            elif a.action == "preview":
                from mossrail_production_exchange import preview
                data = preview(plan, strict_json(read_metadata(a.workspace, a.envelope, MAX_ENVELOPE)))
            else:
                data = {"schema": "mossrail.production-report/v1", "project": plan["project"],
                        "revision": sha(raw), "valid": True}
                if a.action == "status":
                    data.update(summary(plan))
        print(encoding(data).decode(), end="")
        return 0
    except (ImportError, OSError, InventoryError, ValueError, TypeError, RecursionError, PlanError) as exc:
        code = getattr(exc, "code", "MR_PROD_INPUT")
        print(json.dumps({"ok": False, "diagnostic": {"code": code, "message": str(exc)[:320]}}), file=sys.stderr)
        return 3 if code in {"MR_PROD_BUSY", "MR_PROD_REVISION"} else 2
    except Exception as exc:
        code = getattr(exc, "code", None)
        if not code:
            raise
        print(json.dumps({"ok": False, "diagnostic": {"code": code, "message": str(exc)[:320]}}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
