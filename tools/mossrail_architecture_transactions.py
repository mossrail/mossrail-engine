"""Trace review, validation, mutation and reversal on a fixed disposable scene."""

from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from mossrail_build_identity import file_identity
from mossrail_document import Fault, Workspace, decode, encode

BASE = Path(__file__).resolve().parents[1]
SPEC = "mossrail.architecture-transactions/v1"
REPORT = "mossrail.architecture-transactions-report/v1"
PROJECT = "architecture-check"
SCENE = "rooms/fixture.json"
AUTHOR = "scene-author"
REVIEWER = "scene-reviewer"
OWNER = "local-owner"
ORIGINAL = b'{"version":1,"nodes":[{"id":"Root"},{"id":"Marker","parent":"Root"}]}'
POSITION = [4, 6]


def need(ok, message):
    if not ok:
        raise Fault("MR_ARCHITECTURE_TRANSACTIONS", message)


def _rpc(project, engine, pin, policy, actor, method, params, *, write=False):
    request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    command = [str(BASE / "mossrail"), "--workspace", str(project), "--engine", str(engine),
               "--engine-sha256", pin, "--access-policy", str(policy), "--project-id", PROJECT,
               "--session-actor", actor, "rpc"]
    if write:
        command.append("--allow-write")
    process = subprocess.run(command, input=encode(request), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             cwd=BASE, timeout=15,
                             env={"PATH": "/usr/local/bin:/usr/bin:/bin", "LC_ALL": "C.UTF-8",
                                  "PYTHONDONTWRITEBYTECODE": "1"})
    need(process.returncode == 0 and 0 < len(process.stdout) <= 512 * 1024,
         "The fixed managed scene check did not return a bounded reply.")
    reply = decode(process.stdout)
    need(type(reply) is dict and reply.get("jsonrpc") == "2.0" and reply.get("id") == 1
         and ("result" in reply) != ("error" in reply), "Unexpected managed scene reply.")
    return reply


def _result(reply):
    out = reply.get("result")
    need(type(out) is dict, "A registered positive scene action was refused.")
    return out


def _code(reply):
    error = reply.get("error", {})
    diagnostic = error.get("data", {})
    out = diagnostic.get("code")
    need(type(out) is str and out.startswith("MR_"), "A registered scene refusal was not returned.")
    return out


def _snapshot(project):
    return {path.relative_to(project).as_posix(): sha256(path.read_bytes()).hexdigest()
            for path in project.rglob("*") if path.is_file()}


def _run(project, policy, engine, pin):
    path = project / SCENE
    path.parent.mkdir(parents=True)
    path.write_bytes(ORIGINAL)
    common_tools = ["scene.inspect", "scene.apply", "scene.diff", "scene.audit", "scene.history"]
    policy.write_bytes(encode({"schema": "mossrail.access-policy/v1", "rules": [
        {"project": PROJECT, "actor": AUTHOR, "directories": ["rooms"],
         "tools": [*common_tools, "scene.revert"], "operations": ["set_local", "add", "remove", "revert"]},
        {"project": PROJECT, "actor": REVIEWER, "directories": ["rooms"],
         "tools": common_tools, "operations": ["set_local"]},
    ]}))
    policy.chmod(0o600)

    def call(actor, method, params):
        return _rpc(project, engine, pin, policy, actor, method, params, write=actor == AUTHOR)

    def edit(revision, operation, **extra):
        return {"path": SCENE, "expected_revision": revision, "operations": [operation], **extra}

    valid = {"op": "set_local", "id": "Marker", "local": {"position": POSITION}}
    before = sha256(ORIGINAL).hexdigest()
    baseline = _snapshot(project)
    reviewed = _result(call(REVIEWER, "scene.apply", edit(before, valid, dry_run=True)))
    unsigned = call(REVIEWER, "scene.apply", edit(before, valid))
    need(reviewed.get("dry_run") is True and reviewed.get("before") == before and reviewed.get("changed") is True
         and reviewed.get("after") != before and _code(unsigned) == "MR_POLICY_READ_ONLY"
         and _snapshot(project) == baseline, "Read-only preview did not preserve the original workspace.")

    changed = _result(call(AUTHOR, "scene.apply", edit(before, valid)))
    after = sha256(path.read_bytes()).hexdigest()
    need(changed.get("actor") == AUTHOR and changed.get("before") == before
         and changed.get("after") == reviewed.get("after") == after and after != before,
         "The author commit did not match the inspected candidate.")
    committed = _snapshot(project)

    missing_parent = {"op": "add", "id": "Orphan", "parent": "NotInScene"}
    invalid_code = _code(call(AUTHOR, "scene.apply", edit(after, missing_parent)))
    need(invalid_code == "MR_BOUND_ENGINE",
         "The invalid graph was not refused by graph validation.")
    need(_snapshot(project) == committed, "The invalid edit changed the scene or journal.")

    diff = _result(call(REVIEWER, "scene.diff", {"path": SCENE, "base_revision": before,
                                               "expected_revision": after, "fields": ["local"]}))
    need(diff.get("counts") == {"added": 0, "removed": 0, "changed": 1}
         and len(diff.get("rows", [])) == 1 and diff["rows"][0].get("id") == "Marker",
         "The reviewed diff did not capture the deliberate one-node transform.")

    remove_code = _code(call(AUTHOR, "scene.apply", edit(after, {"op": "remove", "id": "Marker"})))
    revert_code = _code(call(AUTHOR, "scene.revert", {"path": SCENE, "expected_revision": after,
                                                       "transaction": changed["transaction"]}))
    need(remove_code == revert_code == "MR_POLICY_APPROVAL" and _snapshot(project) == committed,
         "An unapproved destructive action changed the fixture.")

    # The fixed local test owner explicitly requests exact reversal in this
    # private fixture. This is not a way to authorize a managed session.
    with Workspace(project, engine, native_pin=pin) as workspace:
        rolled = workspace.revert(SCENE, transaction=changed["transaction"], expected_revision=after, actor=OWNER)
    need(path.read_bytes() == ORIGINAL and rolled.get("actor") == OWNER and rolled.get("before") == after
         and rolled.get("after") == before and rolled.get("reverts") == changed["transaction"],
         "Explicit rollback did not restore the original bytes and link the edit.")
    history = _result(call(REVIEWER, "scene.history", {"path": SCENE}))
    audit = _result(call(REVIEWER, "scene.audit", {"path": SCENE, "expected_revision": before}))
    need(history.get("rows") == [rolled, changed] and history.get("total") == 2 and
         history.get("pending") is False and audit.get("tip_matches") is True and
         audit.get("snapshots_verified") == 2 and audit.get("continuity_gap_count") == 0,
         "The audited journal is missing a verified edit or rollback receipt.")
    return {"schema": REPORT, "passed": True, "scope": "fixed-local-temporary-scene",
            "base_revision": before,
            "review": {"actor": REVIEWER, "before": before, "candidate": reviewed["after"],
                       "wrote": False, "write_refused": "MR_POLICY_READ_ONLY"},
            "invalid": {"operation": "add", "case": "missing-parent", "diagnostic": invalid_code,
                        "scene_and_journal_unchanged": True},
            "edit": {"actor": AUTHOR, "operation": "set_local", "before": before, "after": after},
            "diff": {"before": before, "after": after, "counts": diff["counts"], "fields": ["local"]},
            "destructive_denied": {"remove": remove_code, "revert": revert_code, "unchanged": True},
            "rollback": {"actor": OWNER, "operation": "revert", "before": after, "after": before,
                         "linked_to_edit": True, "restored_exact_bytes": True},
            "journal": {"actors": [changed["actor"], rolled["actor"]], "snapshots_verified": 2,
                        "pending": False, "tip_matches": True}}


def run(root, spec):
    if type(spec) is str:
        spec = decode(root.read(spec, 16384)[0])
    need(type(spec) is dict and spec == {"schema": SPEC}, "Expected only the fixed architecture transaction scenario.")
    try:
        engine = Path(root.engine).resolve(strict=True)
        pin = file_identity(engine)["sha256"]
        with TemporaryDirectory(prefix="mossrail-architecture-") as folder:
            host = Path(folder)
            return _run(host / "project", host / "policy.json", engine, pin)
    except (OSError, subprocess.SubprocessError):
        raise Fault("MR_ARCHITECTURE_TRANSACTIONS", "Could not complete the isolated architecture check.") from None
