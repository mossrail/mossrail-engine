#!/usr/bin/env python3
"""Check the frozen specification scope and local acceptance evidence, without executing it."""
import argparse
from collections import Counter
import hashlib
import json
import os
import re
import sys
from pathlib import Path

from asset_inventory import InventoryError, descend, file_fd, project_root
from scene_dependencies import ref_path, strict_json

SPEC_SHA = "395bb642c4c1b72de3cc9e46bb7d6e7fc79a6e672a436e2d9bc248366cc9a5fe"
TARGET_SHA = "40cc6b6bb7b47023be3434717ad2f356fe7a9cbc009ce0c9d1207cff35f97e1e"
FIELDS = {"pending", "partial", "in_development", "complete"}
LEDGER = "docs/REQUIREMENTS.json"
SPEC = "MOSSRAIL_SPECIFICATION.md"
MAX_FILE = 2 * 1024 * 1024
MAX_TOTAL = 16 * 1024 * 1024


class ReadinessError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require(condition, code, message):
    if not condition:
        raise ReadinessError(code, message)


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def read(fd, path, budget):
    *parent, name = ref_path(path)
    with descend(fd, parent) as folder:
        with file_fd(folder, name) as (file, info):
            require(0 < info.st_size <= MAX_FILE and budget[0] + info.st_size <= MAX_TOTAL,
                    "MR_READY_BUDGET", "Readiness evidence exceeds its byte budget or is empty.")
            with os.fdopen(os.dup(file), "rb") as source:
                blob = source.read(info.st_size + 1)
            require(len(blob) == info.st_size, "MR_READY_CHANGED", "Evidence changed during read.")
            budget[0] += len(blob)
            return blob


def _argv(v):
    return isinstance(v,list) and 1<=len(v)<=128 and all(isinstance(a,str) and len(a)<=8192 for a in v)


def _pin(v):
    return isinstance(v,str) and re.fullmatch(r"[a-f0-9]{64}",v) is not None


def attests(proof,section,criterion,spec_pin):
    """Known receipt formats are inert data, never an executable instruction."""
    if not (isinstance(proof,dict) and type(proof.get("section")) is int and proof["section"]==section
            and proof.get("specification_sha256")==spec_pin):
        return False
    if "clauses" in proof or "programs" in proof:
        clauses,programs=proof.get("clauses"),proof.get("programs")
        return (isinstance(clauses,list) and criterion in clauses and isinstance(programs,list) and
                1<=len(programs)<=64 and all(isinstance(c,dict) and type(c.get("exit")) is int
                   and c["exit"]==0 and _argv(c.get("argv")) for c in programs))
    if proof.get("schema")!="mossrail.topic-acceptance/v1" or proof.get("status")!="complete":
        return False
    clauses=proof.get("requirements")
    if not (isinstance(clauses,list) and 1<=len(clauses)<=64 and
            all(isinstance(c,dict) and c.get("result")=="pass" and isinstance(c.get("criterion"),str)
                and isinstance(c.get("verification"),str) and c["verification"].strip() for c in clauses)
            and criterion in [c["criterion"] for c in clauses]):
        return False
    checks=proof.get("checks")
    if checks is None:
        verification=proof.get("verification")
        result=proof.get("result")
        return (isinstance(verification,dict) and _pin(verification.get("receipt_sha256")) and
                isinstance(verification.get("command"),str) and verification["command"].strip() and
                isinstance(result,dict) and result.get("ok") is True)
    if not (isinstance(checks,list) and 1<=len(checks)<=64):
        return False
    for check in checks:
        if not (isinstance(check,dict) and _pin(check.get("log_sha256")) and
                type(check.get("exit")) is int and (_argv(check.get("argv")) or
                isinstance(check.get("name"),str) and check["name"].strip())):
            return False
        if check["exit"]!=0:
            # The historical diagnostics proof deliberately gated preexisting errors.
            expected = (section==12 and check["exit"]==3 and check.get("argv")==
                        ["./mossrail","diagnostics","report","--manifest","manifest.json","--require-clean"])
            if not expected:
                return False
    return any(c["exit"]==0 for c in checks)


def parse_report(root):
    with project_root(root) as fd:
        budget = [0]
        spec, raw = read(fd, SPEC, budget), read(fd, LEDGER, budget)
        d = strict_json(raw)
        require(isinstance(d, dict) and d.get("version") == 1 and d.get("specification") == SPEC
                and d.get("specification_sha256") == digest(spec) == SPEC_SHA,
                "MR_READY_SPEC", "The ledger does not match its specification.")
        source_topics = [(int(i), title) for i, title in re.findall(r"^## (\d+)\. (.+)$", spec.decode("utf8"), re.M)]
        rows = d.get("requirements")
        require(isinstance(rows, list) and len(rows) == 75 and all(isinstance(row, dict) and type(row.get("id")) is int for row in rows)
                and [(row.get("id"), row.get("title")) for row in rows] == source_topics
                and [i for i, _ in source_topics] == list(range(1, 76)),
                "MR_READY_SCOPE", "Numbered requirements differ from the specification.")
        track = d.get("completion_target")
        require(isinstance(track, dict) and isinstance(track.get("ids"), list)
                and len(track["ids"]) == 65 and all(type(i) is int for i in track["ids"])
                and digest(",".join(map(str, track["ids"])).encode()) == TARGET_SHA,
                "MR_READY_TARGET", "The original set of 65 topics must not change.")
        links = {}
        ready, incomplete = [], []
        for row in rows:
            topic, status = row["id"], row.get("status")
            require(isinstance(status, str) and status in FIELDS, "MR_READY_STATE", f"Invalid status on topic {topic}.")
            if status != "complete":
                require(isinstance(row.get("remaining"), str) and bool(row["remaining"].strip()),
                        "MR_READY_REMAINING", f"Missing remaining scope on topic {topic}.")
                if topic in track["ids"]:
                    incomplete.append({"id": topic, "status": status})
                continue
            require(row.get("remaining") == "" and isinstance(row.get("implemented_slice"), str)
                    and bool(row["implemented_slice"].strip()), "MR_READY_CLOSURE",
                    f"Topic {topic} still has remaining work or no implementation.")
            clauses = row.get("acceptance")
            require(isinstance(clauses, list) and 1 <= len(clauses) <= 64, "MR_READY_CLAUSES",
                    f"Missing bounded acceptance criteria on topic {topic}.")
            seen, proof_refs = set(), set()
            for clause in clauses:
                require(isinstance(clause, dict) and clause.get("result") == "pass"
                        and isinstance(clause.get("criterion"), str)
                        and 1 <= len(clause["criterion"].strip()) <= 1400
                        and clause["criterion"].strip() not in seen,
                        "MR_READY_CLAUSE", f"Missing, failed or duplicate criterion on topic {topic}.")
                seen.add(clause["criterion"].strip())
                path = clause.get("evidence")
                require(isinstance(path, str) and path.startswith("docs/evidence/") and path.endswith(".json"),
                        "MR_READY_EVIDENCE", "Use a machine-readable proof within docs/evidence.")
                if path not in links:
                    try:
                        evidence = read(fd, path, budget)
                    except (InventoryError, OSError) as exc:
                        raise ReadinessError("MR_READY_EVIDENCE", "Proof is missing or not a regular in-tree file.") from exc
                    links[path] = (strict_json(evidence), digest(evidence))
                proof, sha = links[path]
                require(attests(proof,topic,clause["criterion"],digest(spec)),
                        "MR_READY_EVIDENCE",f"Proof does not attest this criterion and specification on topic {topic}.")
                proof_refs.add((path, sha))
            if topic in track["ids"]:
                ready.append({"id": topic, "clauses": len(clauses),
                              "proofs": [{"path": path, "sha256": sha} for path, sha in sorted(proof_refs)]})
        counts = dict(Counter(row["status"] for row in rows))
        require(track.get("complete") == len(ready) and d.get("totals") == counts,
                "MR_READY_COUNTERS", "Stored completion counters do not match accepted topics.")
        return {"schema": "mossrail.readiness/v1", "specification_sha256": digest(spec),
                "ledger_sha256": digest(raw), "acceptance_target": 65,
                "ready": not incomplete, "target_complete": len(ready), "totals": counts,
                "accepted": ready, "remaining": incomplete,
                "evidence_mode": "structural, no command execution; quality requires reproducible gates and review"}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workspace", type=Path, default=Path(__file__).resolve().parents[1])
    p.add_argument("--require-complete", action="store_true")
    a = p.parse_args(argv)
    try:
        data = parse_report(a.workspace)
    except ReadinessError as e:
        print(json.dumps({"ok": False, "diagnostic": {"code": e.code, "message": str(e)}}), file=sys.stderr)
        return 2
    except (OSError, InventoryError, TypeError, ValueError, RecursionError):
        print(json.dumps({"ok": False, "diagnostic": {"code": "MR_READY_INPUT",
                                                    "message": "Unreadable or invalid readiness input."}}), file=sys.stderr)
        return 2
    print(json.dumps(data, ensure_ascii=False, sort_keys=True))
    return 3 if a.require_complete and not data["ready"] else 0


if __name__ == "__main__":
    sys.exit(main())
