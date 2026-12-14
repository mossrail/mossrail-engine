#!/usr/bin/env python3
"""Verify real replay seek, rewind, resume and divergence on the native Ronda Neon."""
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT/"tools/mossrail_replay_time_travel.py"
ENGINE = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else ROOT/"build/engine"
SCHEMA = "mossrail.replay-cursor/v1"


def run(*argv, status=0):
    p = subprocess.run(list(map(str, argv)), cwd=ROOT, capture_output=True, text=True, timeout=100)
    assert p.returncode == status, (argv, p.returncode, p.stdout, p.stderr)
    return p.stdout


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(doc):
    return (json.dumps(doc, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":"))+"\n").encode()


def main():
    with tempfile.TemporaryDirectory(prefix="test-mossrail-cursor-") as where:
        work = Path(where)
        project = work/"project"
        capsule = work/"capsule.json"
        plan = work/"plan.json"
        shutil.copytree(ROOT/"demos/portable/ronda-neon", project)
        run(ROOT/"mossrail", "--workspace", project, "project", "migrate", "--id", "ronda-cursor")
        run(sys.executable, ROOT/"tools/replay_capsule.py", "export", "--engine", ENGINE, "--project", project,
            "--input", project/"input.json", "--frames", 200, "--out", capsule)
        before = {p: sha(p.read_bytes()) for p in project.rglob("*") if p.is_file()}
        official = [sys.executable, CLI, "--project", project, "--capsule", capsule, "--plan", plan, "--engine", ENGINE]
        plan.write_bytes(encode({"schema": SCHEMA, "operations": [
            {"op": "seek", "tick":100}, {"op": "step", "ticks":1},
            {"op": "step", "ticks":-1}, {"op": "inspect"},
            {"op": "seek", "tick":18}, {"op": "step", "ticks":1}, {"op": "inspect"},
            {"op": "play", "direction":"forward", "stride":1, "count":3},
            {"op": "seek", "tick":199}, {"op": "inspect"},
            {"op": "play", "direction":"backward", "stride":2, "count":2},
            {"op": "seek", "tick":19}, {"op": "inspect"},
        ]}))
        first = run(*official)
        assert first == run(*official)  # private ephemeral checkpoint identity is reproducible.
        doc = json.loads(first)
        assert doc["ok"] and doc["native_resumes"] >= 7
        assert doc["native_frames_verified"] < 450
        assert doc["metadata"]["resolution"] == [320, 180]
        visits = doc["visits"]
        assert [x["tick"] for x in visits] == [100,101,100,100,18,19,19,20,21,22,199,199,197,195,19,19]
        assert visits[1]["movement"] == {"kind":"native-restore","checkpoint_from_tick":100,"frames":1}
        assert visits[4]["movement"]["kind"] == "native-from-start"
        assert visits[5]["input"] == {"event_index":1,"event_tick":19,"held":["interact"]}
        assert visits[5]["input_mask"] == 32 and visits[5]["checkpoint_next_tick"] == 20
        assert visits[6]["telemetry"]["dialogue"]["actor"] == "keeper"
        assert visits[6]["ecs"] and visits[6]["ecs"] == visits[-1]["ecs"]
        assert visits[6]["checkpoint_sha256"] == visits[-1]["checkpoint_sha256"]
        assert visits[7]["input"] == {"event_index":2,"event_tick":20,"held":[]}
        assert visits[11]["goal"] and visits[11]["ecs_sha256"] == json.loads(capsule.read_bytes())["baseline"]["ecs_sha256"]
        assert visits[12]["from"] == 199 and visits[12]["movement"]["kind"] == "native-restore"
        assert all(sha(p.read_bytes()) == digest for p,digest in before.items())

        # Noninteractive and bounded failure: no partial success report.
        plan.write_bytes(encode({"schema": SCHEMA, "operations": [{"op": "step", "ticks":-1}]}))
        assert json.loads(run(*official, status=2))["diagnostic"]["code"] == "MR_CURSOR_RANGE"
        plan.write_bytes(encode({"schema": SCHEMA, "operations":[{"op":"seek","tick":150}]}))
        forged = json.loads(capsule.read_bytes())
        trace = json.loads(base64.b64decode(forged["baseline"]["base64"]))
        trace["frames"][80]["goal"] = True
        raw = encode(trace)
        forged["baseline"].update(base64=base64.b64encode(raw).decode("ascii"),sha256=sha(raw))
        capsule.write_bytes(encode(forged))
        failure = json.loads(run(*official,status=1))["diagnostic"]
        assert failure["code"] == "MR_CURSOR_DIVERGENCE" and failure["first_different_tick"] == 80
        assert failure["difference"]["path"] == ["goal"]

        original_plan = plan.read_bytes()
        plan.unlink()
        alias = work/"plan-target.json"
        alias.write_bytes(original_plan)
        os.symlink(alias,plan)
        assert json.loads(run(*official,status=2))["diagnostic"]["code"] == "MR_CURSOR_IO"
    print("Replay cursor: native restore, backward seeks, frame stepping, stride, input edges, exact baseline/ECS, stable checkpoint hashes, divergence and IO negatives.")


if __name__ == "__main__":
    main()
