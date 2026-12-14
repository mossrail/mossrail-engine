#!/usr/bin/env python3
"""Capture or reproduce a local Mossrail headless replay from a sealed project."""
import argparse
import base64
from decimal import localcontext
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile

from asset_inventory import InventoryError, project_root
import mossrail_project_kit as kit
import replay_compare
from scene_dependencies import strict_json

SCHEMA = "mossrail.replay-capsule/v1"
INPUT_CAP = 512 * 1024
CAPSULE_CAP = 26 * 1024 * 1024
ENGINE_CAP = 64 * 1024 * 1024
SHA = re.compile(r"[0-9a-f]{64}\Z")
KEYS = {"left", "right", "up", "down", "interact", "jump"}


class Refused(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def need(condition, code, message):
    if not condition:
        raise Refused(code, message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(doc):
    return (json.dumps(doc, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def plain_file(path, cap):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(path, flags), "rb") as source:
        info = os.fstat(source.fileno())
        need(stat.S_ISREG(info.st_mode), "MR_CAPSULE_IO", "Expected a local regular file.")
        need(0 < info.st_size <= cap, "MR_CAPSULE_LIMIT", "File is empty or exceeds the byte limit.")
        data = source.read(cap + 1)
        need(0 < len(data) <= cap, "MR_CAPSULE_LIMIT", "File is empty or exceeds the byte limit.")
        return data


def input_doc(doc, ticks):
    code = "MR_CAPSULE_INPUT"
    need(isinstance(doc, dict) and set(doc) == {"events"} and isinstance(doc["events"], list)
         and len(doc["events"]) <= 4096, code, "Expected an events-only input document (up to 4096 events).")
    last = -1
    for row in doc["events"]:
        need(isinstance(row, dict) and set(row) == {"frame", "keys"} and
             type(row["frame"]) is int and last < row["frame"] < ticks and
             isinstance(row["keys"], list) and len(row["keys"]) <= 6 and
             all(isinstance(key, str) and key in KEYS for key in row["keys"]) and
             len(set(row["keys"])) == len(row["keys"]), code,
             "Events require sorted unique in-range ticks and known unique keys.")
        last = row["frame"]
    return doc


def load_input(path, ticks):
    try:
        doc = strict_json(plain_file(path, INPUT_CAP))
    except (RecursionError, ValueError) as error:
        if isinstance(error, Refused):
            raise
        raise Refused("MR_CAPSULE_INPUT", "Input is not strict UTF-8 JSON.") from error
    return input_doc(doc, ticks)


def verified_stage(project, staging, expected=None):
    staging.mkdir(mode=0o700)
    with project_root(project) as source:
        raw = kit.read_bytes(source, kit.MANIFEST, 16 * 1024)
        lock = kit.lock_payload(source, raw)
        pin = {"id": lock["project_id"], "entry": lock["entry"], "lock_sha256": digest(kit.encoded(lock))}
        need(kit.check(source, lock)["ok"], "MR_CAPSULE_PROJECT", "Project has unsealed source changes.")
        if expected is not None:
            need(pin == expected, "MR_CAPSULE_PROJECT", "Project lock differs from the capsule.")
        # Execute only against a private copy, matching each locked byte again
        # at copy time. Assets outside the lock cannot resolve in this snapshot.
        declarations = kit.manifest(raw)
        with project_root(staging) as target, kit.WriteSet(target) as writes:
            for folder in (*kit.FOLDERS, *declarations["legacy_roots"]):
                writes.folder(folder)
            for row in lock["files"]:
                kit.copy_source(source, writes, row)
    return pin


def stage_engine(engine, staging, expected=None, allow_change=False):
    binary = plain_file(engine, ENGINE_CAP)
    current = digest(binary)
    need(binary.startswith(b"\x7fELF"), "MR_CAPSULE_ENGINE", "Expected a native Linux ELF engine.")
    need(expected is None or current == expected or allow_change, "MR_CAPSULE_ENGINE",
         "Engine SHA-256 differs; opt in to comparing a different local engine.")
    staging.write_bytes(binary)
    staging.chmod(0o700)
    return current


def native(engine, project, controls, ticks, scratch):
    script = scratch / "input.json"
    script.write_bytes(encode(controls))
    output = scratch / "run"
    result = subprocess.run([str(engine), "--project", str(project), "--frames", str(ticks),
                             "--headless", "1", "--ecs", "1", "--input", str(script), "--out", str(output)],
                            cwd=scratch, env={"PATH": os.defpath, "LC_ALL": "C"},
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            timeout=30, check=False)
    need(result.returncode == 0, "MR_CAPSULE_RUNTIME", "Native headless run did not complete.")
    telemetry = output / "telemetry.json"
    trace = replay_compare.trace(telemetry)
    need(len(trace[1]) == ticks, "MR_CAPSULE_RUNTIME", "Native run returned a different tick count.")
    return trace, plain_file(telemetry, replay_compare.MAX_BYTES), digest(
        plain_file(output / "world.ecs.json", 8 * 1024 * 1024))


def publish(target, data):
    need(len(data) <= CAPSULE_CAP, "MR_CAPSULE_LIMIT", "Capsule exceeds the byte limit.")
    with tempfile.NamedTemporaryFile(prefix=".mossrail-replay-", dir=target.parent) as temporary:
        temporary.write(data)
        temporary.flush()
        os.fsync(temporary.fileno())
        try:
            os.link(temporary.name, target, follow_symlinks=False)
        except FileExistsError as error:
            raise Refused("MR_CAPSULE_EXISTS", "Destination already exists.") from error


def is_sha(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None


def read_capsule(path):
    code = "MR_CAPSULE_FORMAT"
    content = plain_file(path, CAPSULE_CAP)
    doc = strict_json(content)
    need(isinstance(doc, dict) and set(doc) == {"schema", "frames", "project", "engine_sha256", "input", "baseline"}
         and doc["schema"] == SCHEMA and type(doc["frames"]) is int and 1 <= doc["frames"] <= 3600,
         code, "Expected a supported Mossrail v1 capsule and 1..3600 ticks.")
    project = doc["project"]
    need(isinstance(project, dict) and set(project) == {"id", "entry", "lock_sha256"}
         and isinstance(project["id"], str) and kit.PROJECT_ID.fullmatch(project["id"])
         and is_sha(project["lock_sha256"]), code, "Invalid project pin.")
    kit.allowed_path(project["entry"])
    controls = doc["input"]
    baseline = doc["baseline"]
    need(is_sha(doc["engine_sha256"]) and isinstance(controls, dict) and set(controls) == {"sha256", "data"}
         and isinstance(baseline, dict) and set(baseline) == {"sha256", "base64", "ecs_sha256"}
         and isinstance(baseline["base64"], str) and is_sha(baseline["ecs_sha256"]),
         code, "Missing engine/input/baseline pin.")
    input_doc(controls["data"], doc["frames"])
    data = base64.b64decode(baseline["base64"], validate=True)
    need(0 < len(data) <= replay_compare.MAX_BYTES, "MR_CAPSULE_LIMIT", "Baseline exceeds the trace byte limit.")
    need(digest(data) == baseline["sha256"] and digest(encode(controls["data"])) == controls["sha256"] and
         base64.b64encode(data).decode("ascii") == baseline["base64"] and encode(doc) == content,
         "MR_CAPSULE_DIGEST", "Capsule paths/records or baseline/input pins changed.")
    return doc, data


def execute(args):
    with tempfile.TemporaryDirectory(prefix="mossrail-replay-capsule-") as working:
        scratch = Path(working).resolve()
        stage = scratch / "project"
        engine = scratch / "engine"
        if args.action == "export":
            need(1 <= args.frames <= 3600, "MR_CAPSULE_LIMIT", "Frames must be 1..3600.")
            controls = load_input(args.input, args.frames) if args.input else {"events": []}
            pin = verified_stage(args.project, stage)
            binary = stage_engine(args.engine, engine)
            trace, data, ecs = native(engine, stage, controls, args.frames, scratch)
            doc = {"schema": SCHEMA, "frames": args.frames, "project": pin, "engine_sha256": binary,
                   "input": {"sha256": digest(encode(controls)), "data": controls},
                   "baseline": {"sha256": digest(data), "base64": base64.b64encode(data).decode("ascii"), "ecs_sha256": ecs}}
            publish(args.out, encode(doc))
            return {"schema": SCHEMA, "ok": True, "status": "exported", "frames": args.frames,
                    "project": pin, "goal": trace[1][-1]["goal"], "trace_sha256": doc["baseline"]["sha256"]}
        doc, data = read_capsule(args.capsule)
        expected = scratch / "baseline.json"
        expected.write_bytes(data)
        baseline = replay_compare.trace(expected)
        need(len(baseline[1]) == doc["frames"], "MR_CAPSULE_FORMAT", "Baseline tick count differs from the capsule.")
        controls = load_input(args.current_input, doc["frames"]) if args.current_input else doc["input"]["data"]
        verified_stage(args.project, stage, doc["project"])
        binary = stage_engine(args.engine, engine, doc["engine_sha256"], args.allow_engine_change)
        current, raw, ecs = native(engine, stage, controls, doc["frames"], scratch)
        with localcontext() as ctx:
            ctx.prec = 256
            diff = replay_compare.compare(baseline, current, {}, 20)
        ecs_equal = ecs == doc["baseline"]["ecs_sha256"]
        traces_equal = digest(raw) == doc["baseline"]["sha256"]
        return {"schema": SCHEMA, "ok": diff["ok"] and ecs_equal,
                "status": "reproduced" if diff["ok"] and ecs_equal else "diverged",
                "first_difference": diff["first_difference"], "different_ticks": diff["different_ticks"],
                "first_different_tick": diff["ticks"][0]["tick"] if diff["ticks"] else None,
                "ecs_equal": ecs_equal, "telemetry_bytes_equal": traces_equal,
                "engine_equal": binary == doc["engine_sha256"],
                "input_equal": digest(encode(controls)) == doc["input"]["sha256"]}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--project", type=Path, required=True, help="sealed Project Kit directory")
    common.add_argument("--engine", type=Path, default=Path(__file__).resolve().parents[1] / "build/engine",
                        help="trusted local native Linux engine (never taken from the capsule)")
    commands = cli.add_subparsers(dest="action", required=True)
    ex = commands.add_parser("export", parents=[common], help="capture a versioned capsule")
    ex.add_argument("--input", type=Path)
    ex.add_argument("--frames", type=int, required=True)
    ex.add_argument("--out", type=Path, required=True)
    check = commands.add_parser("reproduce", parents=[common], help="import and compare without editing the project")
    check.add_argument("--capsule", type=Path, required=True)
    check.add_argument("--current-input", type=Path, help="explicit alternate local input for diagnosis")
    check.add_argument("--allow-engine-change", action="store_true", help="compare another trusted local engine")
    args = cli.parse_args(argv)
    try:
        report = execute(args)
        status = 0 if report["ok"] else 1
    except (Refused, InventoryError, kit.ProjectError, replay_compare.Invalid, UnicodeError,
            OSError, RecursionError, ValueError, subprocess.SubprocessError) as error:
        message = str(error) if hasattr(error, "code") else "Could not read or execute the bounded local replay."
        code = getattr(error, "code", "MR_CAPSULE_IO" if isinstance(error, OSError) else
                       "MR_CAPSULE_RUNTIME" if isinstance(error, subprocess.SubprocessError) else "MR_CAPSULE_FORMAT")
        report = {"schema": SCHEMA, "ok": False, "diagnostic": {"code": code, "message": message}}
        status = 2
    print(json.dumps(report, separators=(",", ":"), ensure_ascii=True))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
