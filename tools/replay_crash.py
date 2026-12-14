#!/usr/bin/env python3
"""Capture or reproduce a bounded failure of a trusted local Mossrail replay."""
import argparse
import json
import os
from pathlib import Path
import re
import resource
import signal
import subprocess
import tempfile

from asset_inventory import InventoryError, file_fd, project_root
from mossrail_project_kit import ProjectError
from replay_capsule import Refused, digest, encode, input_doc, is_sha, load_input, need, plain_file
from replay_capsule import publish, stage_engine, verified_stage
from scene_dependencies import strict_json

SCHEMA = "mossrail.replay-crash/v1"
MAX_RECEIPT = 512 * 1024
FILE_BYTES = 32 * 1024 * 1024
TELEMETRY_LIMIT = 8 * 1024 * 1024
LINE_LIMIT = 64 * 1024
KINDS = {"completed", "exit", "signal", "timeout"}


def limit_child():
    # This CLI does not start other Python threads. The limiter is applied in the
    # child just before exec; the executable must still be trusted local code.
    for key, wanted in ((resource.RLIMIT_FSIZE, FILE_BYTES), (resource.RLIMIT_CORE, 0)):
        _, hard = resource.getrlimit(key)
        cap = wanted if hard == resource.RLIM_INFINITY else min(wanted, hard)
        resource.setrlimit(key, (cap, cap))


def replay_progress(output, wanted):
    """Return a validated prefix index only; never export any report bytes."""
    last = None
    try:
        with project_root(output) as root:
            with file_fd(root, "telemetry.json") as (fd, _):
                with os.fdopen(os.dup(fd), "rb") as stream:
                    line = stream.readline(LINE_LIMIT + 1)
                    suffix = b',"frames":[\n'
                    if len(line) > LINE_LIMIT or not line.endswith(suffix):
                        return last, False
                    head = strict_json(line[:-len(suffix)] + b"}")
                    if (not isinstance(head, dict) or type(head.get("version")) is not int or head["version"] != 1
                        or type(head.get("frame_count")) is not int or head["frame_count"] != wanted
                        or head.get("visual_diagnostics") is not False):
                        return last, False
                    used = len(line)
                    for i in range(wanted):
                        line = stream.readline(LINE_LIMIT + 1)
                        used += len(line)
                        if len(line) > LINE_LIMIT or used > TELEMETRY_LIMIT:
                            return last, False
                        # If the crash interrupted the write, a complete final
                        # row may have no line separator but must still parse.
                        commas = line.endswith(b",\n")
                        raw = line[:-2] if commas else line
                        frame = strict_json(raw)
                        if (not isinstance(frame, dict) or type(frame.get("frame")) is not int or frame["frame"] != i
                            or type(frame.get("goal")) is not bool or any(not isinstance(frame.get(k), list)
                                      for k in ("entities", "events", "collisions", "warnings"))):
                            return last, False
                        last = i
                        if i + 1 < wanted and not commas:
                            return last, False
                        if i + 1 == wanted:
                            return last, bool(line.endswith(b"\n") and not commas and stream.read(4) == b"]}\n")
    except (OSError, InventoryError, ValueError, UnicodeError, RecursionError):
        pass
    return last, False


def execute_pinned(engine, project, controls, ticks, budget_ms, work):
    input_file = work / "input.json"
    input_file.write_bytes(encode(controls))
    output = work / "run"
    process = subprocess.Popen(
        [str(engine), "--project", str(project), "--frames", str(ticks), "--headless", "1",
         "--input", str(input_file), "--out", str(output)],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        cwd=work, env={"LC_ALL": "C", "PATH": os.defpath}, start_new_session=True, preexec_fn=limit_child)
    try:
        process.wait(timeout=budget_ms / 1000)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()
        kind = "timeout"
    else:
        kind = "completed" if process.returncode == 0 else "exit" if process.returncode > 0 else "signal"
    last, complete = replay_progress(output, ticks)
    return {"kind": kind, "exit_code": process.returncode if kind in ("completed", "exit") else None,
            "signal": -process.returncode if kind == "signal" else None,
            "last_complete_tick": last, "telemetry_complete": complete}


def integer(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def limits(ticks, budget_ms):
    need(integer(ticks, 1, 3600), "MR_CRASH_LIMIT", "Expected 1..3600 frames.")
    need(integer(budget_ms, 100, 60000), "MR_CRASH_LIMIT", "Expected timeout of 100..60000 milliseconds.")


def read_receipt(path):
    raw = plain_file(path, MAX_RECEIPT)
    receipt = strict_json(raw)
    code = "MR_CRASH_RECEIPT"
    need(isinstance(receipt, dict) and set(receipt) == {"sha256", "payload"} and
         isinstance(receipt["payload"], dict), code, "Invalid receipt envelope.")
    payload = receipt["payload"]
    need(set(payload) == {"schema", "frames", "timeout_ms", "pins", "input", "outcome"} and
         payload["schema"] == SCHEMA, code, "Invalid receipt version or fields.")
    limits(payload["frames"], payload["timeout_ms"])
    pins = payload["pins"]
    need(isinstance(pins, dict) and set(pins) == {"engine_sha256", "project_lock_sha256", "input_sha256"} and
         all(is_sha(d) for d in pins.values()), code, "Invalid run pins.")
    input_doc(payload["input"], payload["frames"])
    need(digest(encode(payload["input"])) == pins["input_sha256"], "MR_CRASH_PIN", "Input pin differs.")
    outcome = payload["outcome"]
    need(isinstance(outcome, dict) and set(outcome) == {"kind", "exit_code", "signal", "last_complete_tick", "telemetry_complete"}
         and isinstance(outcome["kind"], str) and outcome["kind"] in KINDS and type(outcome["telemetry_complete"]) is bool,
         code, "Invalid run outcome.")
    kind, exit_code, sig, last = (outcome[k] for k in ("kind", "exit_code", "signal", "last_complete_tick"))
    need((kind == "completed" and integer(exit_code, 0, 0) and sig is None) or
         (kind == "exit" and integer(exit_code, 1, 255) and sig is None) or
         (kind == "signal" and exit_code is None and integer(sig, 1, 127)) or
         (kind == "timeout" and exit_code is None and sig is None), code, "Invalid failure class.")
    need((last is None or integer(last, 0, payload["frames"] - 1)) and
         (not outcome["telemetry_complete"] or last == payload["frames"] - 1),
         code, "Invalid progress state.")
    need(digest(encode(payload)) == receipt["sha256"] and encode(receipt) == raw,
         "MR_CRASH_PIN", "Receipt checksum or canonical structure differs.")
    return payload


def run(args):
    is_repro = args.command == "reproduce"
    original = read_receipt(args.receipt) if is_repro else None
    ticks, ms = (original["frames"], original["timeout_ms"]) if original else (args.frames, args.timeout_ms)
    limits(ticks, ms)
    controls = original["input"] if original else load_input(args.input, ticks) if args.input else {"events": []}
    if args.out.exists() or args.out.is_symlink():
        raise Refused("MR_CAPSULE_EXISTS", "Destination already exists.")
    with tempfile.TemporaryDirectory(prefix="mossrail-crash-") as directory:
        work = Path(directory).resolve()
        project, engine = work / "project", work / "engine"
        observed = verified_stage(args.project, project)
        quoted = original["pins"] if original else {}
        need(not original or observed["lock_sha256"] == quoted["project_lock_sha256"],
             "MR_CRASH_PIN", "Project lock differs.")
        engine_hash = stage_engine(args.engine, engine, quoted.get("engine_sha256"))
        pins = {"engine_sha256": engine_hash, "project_lock_sha256": observed["lock_sha256"],
                "input_sha256": digest(encode(controls))}
        outcome = execute_pinned(engine, project, controls, ticks, ms, work)
    payload = {"schema": SCHEMA, "frames": ticks, "timeout_ms": ms, "pins": pins, "input": controls, "outcome": outcome}
    publish(args.out, encode({"sha256": digest(encode(payload)), "payload": payload}))
    # Failure receipts are useful results. In reproduce mode the exit status
    # expresses whether the recorded outcome was reproduced, not whether it crashed.
    matched = outcome == original["outcome"] if original else None
    ok = matched if original else outcome["kind"] == "completed"
    return {"schema": SCHEMA, "ok": ok, "matched": matched, "outcome": outcome}, 0 if ok else 1


def main(argv=None):
    root = argparse.ArgumentParser(description=__doc__)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--project", type=Path, required=True, help="local Project Kit directory with a matching seal")
    common.add_argument("--engine", type=Path, required=True, help="explicit trusted local native Linux engine")
    common.add_argument("--out", type=Path, required=True, help="new receipt file; never overwritten")
    choices = root.add_subparsers(dest="command", required=True)
    capture = choices.add_parser("run", parents=[common])
    capture.add_argument("--frames", type=int, required=True)
    capture.add_argument("--input", type=Path)
    capture.add_argument("--timeout-ms", type=int, default=30000)
    repro = choices.add_parser("reproduce", parents=[common])
    repro.add_argument("--receipt", type=Path, required=True)
    args = root.parse_args(argv)
    try:
        report, status = run(args)
    except (Refused, InventoryError, ProjectError, OSError, ValueError, UnicodeError, RecursionError,
            subprocess.SubprocessError) as error:
        code = getattr(error, "code", "MR_CRASH_IO" if isinstance(error, OSError) else "MR_CRASH_RECEIPT")
        if not isinstance(code, str) or not re.fullmatch(r"MR_[A-Z0-9_]{2,48}", code):
            code = "MR_CRASH_IO"
        # Do not relay raw exception strings; local filenames and program text
        # can appear inside system and integration errors.
        report = {"schema": SCHEMA, "ok": False, "diagnostic": {"code": code}}
        status = 2
    print(json.dumps(report, separators=(",", ":"), ensure_ascii=True))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
