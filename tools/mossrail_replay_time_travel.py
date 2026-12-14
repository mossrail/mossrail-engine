#!/usr/bin/env python3
"""Move a bounded replay cursor using private native gameplay checkpoints."""
from __future__ import annotations

import argparse
from bisect import bisect_right
import json
import os
from pathlib import Path
import resource
import subprocess
import tempfile
from time import monotonic

from asset_inventory import InventoryError
import mossrail_project_kit as kit
import replay_capsule as capsule
import replay_compare
from scene_dependencies import strict_json

PLAN = "mossrail.replay-cursor/v1"
SCHEMA = "mossrail.replay-time-travel/v1"
MAX_PLAN = 128 * 1024
MAX_REPORT = 16 * 1024 * 1024
MAX_ECS = 8 * 1024 * 1024
MAX_VISITS = 96
MAX_WORK = 18000
MAX_RETAINED = 64 * 1024 * 1024
DEADLINE = 70
ROOT = Path(__file__).resolve().parents[1]


class ReplayError(ValueError):
    def __init__(self, code, message, **extra):
        super().__init__(message)
        self.code = code
        self.extra = extra


def require(condition, code, message, **extra):
    if not condition:
        raise ReplayError(code, message, **extra)


def integer(v, lower, upper):
    return type(v) is int and lower <= v <= upper


def load_plan(path, length):
    data = strict_json(capsule.plain_file(path, MAX_PLAN))
    code = "MR_CURSOR_PLAN"
    require(type(data) is dict and set(data) == {"schema", "operations"} and data["schema"] == PLAN,
            code, "Expected a v1 replay cursor plan.")
    ops = data["operations"]
    require(type(ops) is list and 1 <= len(ops) <= MAX_VISITS, code, "Plan must contain 1–96 cursor operations.")
    visits = []
    tick = -1

    def record(next_tick, name, index, **fields):
        nonlocal tick
        require(integer(next_tick, 0, length-1), "MR_CURSOR_RANGE", "Cursor moved outside the replay.",
                operation=index, tick=next_tick, frames=length)
        require(len(visits) < MAX_VISITS, "MR_CURSOR_LIMIT", "Too many cursor visits in the expanded plan.")
        visits.append({"op": name, "operation": index, "from": tick, "tick": next_tick, **fields})
        tick = next_tick

    for i, op in enumerate(ops):
        require(type(op) is dict and type(op.get("op")) is str, code, "Missing cursor operation.", operation=i)
        name = op["op"]
        if name == "seek":
            require(set(op) == {"op", "tick"} and type(op["tick"]) is int,
                    code, "seek requires an integer tick.", operation=i)
            record(op["tick"], name, i)
        elif name == "step":
            require(set(op) == {"op", "ticks"} and integer(op["ticks"], -1, 1) and op["ticks"] != 0,
                    code, "step requires ticks +1 or -1.", operation=i)
            record(tick+op["ticks"], name, i)
        elif name == "inspect":
            require(set(op) == {"op"}, code, "inspect takes no extra fields.", operation=i)
            record(tick, name, i)
        elif name == "play":
            require(set(op) == {"op", "direction", "count", "stride"}
                    and op["direction"] in ("forward", "backward") and integer(op["count"], 1, 60)
                    and integer(op["stride"], 1, 30),
                    code, "play requires direction, count 1–60 and stride 1–30.", operation=i)
            for _ in range(op["count"]):
                delta = op["stride"] if op["direction"] == "forward" else -op["stride"]
                record(tick+delta, name, i, direction=op["direction"], stride=op["stride"])
        else:
            raise ReplayError(code, "Unsupported cursor operation.", operation=i)
    return visits


def first_difference(wanted, actual):
    diff = next(replay_compare.changes(wanted, actual, {}, set(), {}), None)
    if diff is None:
        return None
    path, cause, expected, got = diff
    return {"path": list(path), "code": cause,
            "expected": replay_compare.preview(expected), "actual": replay_compare.preview(got)}


def set_process_limit():
    # Child is a user-selected Linux-native engine. Limit each file it
    # can emit even when a valid project would produce very large receipts.
    _, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    limit = replay_compare.MAX_BYTES if hard == resource.RLIM_INFINITY else min(hard, replay_compare.MAX_BYTES)
    resource.setrlimit(resource.RLIMIT_FSIZE, (limit, hard))


class Cursor:
    def __init__(self, scratch, engine, project, controls, baseline, metadata, final_ecs):
        self.scratch, self.engine, self.project = scratch, engine, project
        self.events = controls["events"]
        self.positions = [e["frame"] for e in self.events]
        self.baseline, self.metadata, self.final_ecs = baseline, metadata, final_ecs
        self.points = {}
        self.work = 0
        self.resumes = 0
        self.retained = 0
        self.started = monotonic()

    def input_at(self, tick):
        pos = bisect_right(self.positions, tick)-1
        row = self.events[pos] if pos >= 0 else {"frame": None, "keys": []}
        return {"event_index": pos if pos >= 0 else None, "event_tick": row["frame"], "held": row["keys"]}

    def slice_input(self, start, finish):
        hold = self.input_at(start)["held"]
        relative = [{"frame": 0, "keys": hold}]
        relative.extend({"frame": t-start, "keys": self.events[i]["keys"]}
                        for i, t in enumerate(self.positions) if start < t <= finish)
        return {"events": relative}

    def arrive(self, tick):
        if tick in self.points:
            return self.points[tick], {"kind": "cached", "checkpoint_from_tick": tick, "frames": 0}
        prior = max((p for p in self.points if p < tick), default=-1)
        start_frame = prior+1
        count = tick-start_frame+1
        require(self.work+count <= MAX_WORK, "MR_CURSOR_LIMIT", "Replay simulation budget exceeded.")
        elapsed = monotonic()-self.started
        require(elapsed < DEADLINE, "MR_CURSOR_LIMIT", "Replay cursor deadline reached.")
        run = self.scratch / ("tick-"+str(tick))
        saves = run / "saves"
        saves.mkdir(mode=0o700, parents=True)
        checkpoint = saves / "cursor.save.json"
        controls = run / "input.json"
        controls.write_bytes(capsule.encode(self.slice_input(start_frame, tick)))
        cmd = [str(self.engine), "--project", str(self.project), "--headless", "1", "--ecs", "1",
               "--frames", str(count), "--input", str(controls), "--out", str(run/"native"),
               "--save-root", str(saves), "--save-slot", "cursor"]
        if prior >= 0:
            checkpoint.write_bytes(capsule.plain_file(self.points[prior]["checkpoint"], MAX_ECS))
            checkpoint.chmod(0o600)
            cmd.extend(("--resume", "1"))
        result = subprocess.run(cmd, cwd=run, env={"PATH": os.defpath, "LC_ALL": "C"},
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                timeout=max(.1, min(15, DEADLINE-elapsed)), preexec_fn=set_process_limit)
        require(result.returncode == 0, "MR_CURSOR_RUNTIME", "Native checkpoint replay failed.",
                tick=tick, checkpoint_from_tick=prior if prior >= 0 else None, exit_code=result.returncode)
        self.work += count
        self.resumes += int(prior >= 0)
        native = replay_compare.load(run/"native"/"telemetry.json")
        frames = native.get("frames", []) if type(native) is dict else []
        require(len(frames) == count and native.get("start_frame") == start_frame and
                native.get("restored_from") == ("primary" if prior >= 0 else "new"),
                "MR_CURSOR_RUNTIME", "Wrong tick or checkpoint selected by native replay.", tick=tick)
        meta_diff = first_difference(self.metadata, {key: native.get(key) for key in self.metadata})
        if meta_diff is not None:
            raise ReplayError("MR_CURSOR_DIVERGENCE", "Native run metadata diverges from the pinned replay.",
                              first_different_tick=None, difference=meta_diff)
        for f, actual in enumerate(frames, start_frame):
            difference = first_difference(self.baseline[f], actual)
            if difference is not None:
                raise ReplayError("MR_CURSOR_DIVERGENCE", "Native segment diverges from the pinned replay.",
                                  first_different_tick=f, difference=difference)
        path = run/"native"/"world.ecs.json"
        world_raw = capsule.plain_file(path, MAX_ECS)
        world_sha = capsule.digest(world_raw)
        if tick == len(self.baseline)-1:
            require(world_sha == self.final_ecs, "MR_CURSOR_DIVERGENCE", "Final ECS does not match the capsule.",
                    first_different_tick=tick, difference={"path": ["ecs_sha256"],
                    "expected": self.final_ecs, "actual": world_sha})
        raw = capsule.plain_file(checkpoint, MAX_ECS)
        state = strict_json(raw).get("payload", {}).get("state", {})
        require(state.get("next_frame") == tick+1, "MR_CURSOR_RUNTIME", "Checkpoint could not prove its next input tick.", tick=tick)
        # The actual (not assumed) checkpoint input must match this selected native frame.
        order = ("left", "right", "up", "down", "jump", "interact")
        mask = sum(1 << i for i, key in enumerate(order) if key in self.input_at(tick)["held"])
        require(state.get("control", {}).get("input") == mask, "MR_CURSOR_RUNTIME",
                "Checkpoint retained a different held-input mask.", tick=tick)
        point = {"checkpoint": checkpoint, "checkpoint_sha256": capsule.digest(raw), "world": path,
                 "ecs_sha256": world_sha, "checkpoint_next_tick": tick+1, "input_mask": mask}
        self.retained += len(world_raw)+len(raw)
        require(self.retained <= MAX_RETAINED, "MR_CURSOR_LIMIT", "Private checkpoint and snapshot cache exceeds 64 MiB.")
        (run/"native"/"telemetry.json").unlink()
        (saves/"cursor.bak.json").unlink(missing_ok=True)
        self.points[tick] = point
        return point, {"kind": "native-restore" if prior >= 0 else "native-from-start",
                       "checkpoint_from_tick": prior if prior >= 0 else None, "frames": count}

    def visit(self, plan_row, raw_baseline):
        tick = plan_row["tick"]
        point, movement = self.arrive(tick)
        out = {**plan_row, "movement": movement, "input": self.input_at(tick), "input_mask": point["input_mask"],
               "checkpoint_next_tick": point["checkpoint_next_tick"], "checkpoint_sha256": point["checkpoint_sha256"],
               "ecs_sha256": point["ecs_sha256"], "events": raw_baseline[tick]["events"], "goal": raw_baseline[tick]["goal"]}
        if plan_row["op"] == "inspect":
            out["telemetry"] = raw_baseline[tick]
            out["ecs"] = strict_json(capsule.plain_file(point["world"], MAX_ECS))
        return out


def report_bytes(doc):
    result = bytearray()
    for part in json.JSONEncoder(ensure_ascii=True, allow_nan=False, separators=(",", ":"),
                                 sort_keys=True).iterencode(doc):
        require(len(result)+len(part)<MAX_REPORT, "MR_CURSOR_LIMIT", "Cursor report exceeds 16 MiB.")
        result.extend(part.encode("ascii"))
    result.append(10)
    return bytes(result)


def execute(args):
    pinned, raw = capsule.read_capsule(args.capsule)
    visits = load_plan(args.plan, pinned["frames"])
    with tempfile.TemporaryDirectory(prefix="mossrail-replay-cursor-") as tmp:
        scratch = Path(tmp)
        staged = scratch/"project"
        binary = scratch/"engine"
        path = scratch/"baseline.json"
        path.write_bytes(raw)
        trace_meta, checked = replay_compare.trace(path)
        require(len(checked) == pinned["frames"], "MR_CURSOR_BASELINE", "Baseline and capsule length differ.")
        del checked
        baseline = replay_compare.load(path)["frames"]
        decoded = strict_json(raw)
        display = decoded["frames"]
        meta_keys = ("version", "seed", "resolution", "fps")
        meta = {key: trace_meta[key] for key in meta_keys}
        capsule.verified_stage(args.project, staged, pinned["project"])
        capsule.stage_engine(args.engine, binary, pinned["engine_sha256"])
        cursor = Cursor(scratch, binary, staged, pinned["input"]["data"], baseline, meta,
                        pinned["baseline"]["ecs_sha256"])
        output = []
        # Bound cumulative receipts before retaining more full state objects.
        bytes_so_far = 0
        for visit in visits:
            item = cursor.visit(visit, display)
            bytes_so_far += len(report_bytes(item))
            require(bytes_so_far < MAX_REPORT, "MR_CURSOR_LIMIT", "Cursor report exceeds 16 MiB.")
            output.append(item)
        return {"ok": True, "schema": SCHEMA, "project": pinned["project"], "frames": pinned["frames"],
                "input_sha256": pinned["input"]["sha256"], "engine_sha256": pinned["engine_sha256"],
                "native_resumes": cursor.resumes, "native_frames_verified": cursor.work,
                "last_tick": output[-1]["tick"], "visits": output,
                "metadata": {key: decoded[key] for key in meta_keys}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True, help="sealed local project")
    parser.add_argument("--capsule", type=Path, required=True, help="replay capsule v1")
    parser.add_argument("--plan", type=Path, required=True, help="cursor operation plan v1")
    parser.add_argument("--engine", type=Path, default=ROOT/"build/engine", help="trusted local Linux native engine")
    args = parser.parse_args(argv)
    try:
        sysout(report_bytes(execute(args)))
        return 0
    except (ReplayError, capsule.Refused, replay_compare.Invalid, kit.ProjectError, InventoryError) as e:
        info = {"code": e.code, "message": str(e), **getattr(e, "extra", {})}
        status = 1 if info["code"] == "MR_CURSOR_DIVERGENCE" else 2
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError) as e:
        info = {"code": "MR_CURSOR_IO", "message": str(e)[:240]}
        status = 2
    sysout(report_bytes({"ok": False, "schema": SCHEMA, "diagnostic": info}))
    return status


def sysout(raw):
    import sys
    sys.stdout.buffer.write(raw)


if __name__ == "__main__":
    raise SystemExit(main())
