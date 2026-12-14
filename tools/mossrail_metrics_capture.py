#!/usr/bin/env python3
"""Measure fixed local Mossrail build and headless runtime actions.

Only this trusted checkout may build; only its fixed build/engine is run.
Projects must be explicitly trusted. These measurements are not a sandbox,
a clean-build guarantee, or rendered-frame/GPU performance.
"""
import argparse
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import tempfile
import time

SCHEMA = "mossrail.metrics-events/v1"
ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "build/engine"
MAKE = "/usr/bin/make"
TASK = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}\Z")
MAX_BUILD_SECONDS = 300
MAX_RUNTIME_SECONDS = 60
MAX_BUILD_ENTRIES = 20_000
MAX_TELEMETRY_BYTES = 32 * 1024 * 1024
MAX_FRAMES = 3600


class CaptureError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise CaptureError(message)


def process_sample(argv, *, cwd, scratch, timeout):
    """Use wait4 for this invocation, not aggregate prior child resource stats."""
    start_ms = time.time_ns() // 1_000_000
    start = time.monotonic_ns()
    deadline = start + timeout * 1_000_000_000
    env = {"PATH": os.defpath, "LC_ALL": "C", "LANG": "C", "TZ": "UTC",
           "HOME": str(scratch), "TMPDIR": str(scratch)}
    process = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               start_new_session=True)
    try:
        while True:
            pid, status, usage = os.wait4(process.pid, os.WNOHANG)
            end = time.monotonic_ns()
            if pid:
                process.returncode = os.waitstatus_to_exitcode(status)
                break
            require(end < deadline, "The fixed metrics command exceeded its wall-time limit.")
            time.sleep(max(0, min(.001, (deadline - end) / 1_000_000_000)))
    finally:
        if process.returncode is None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            _, status, _ = os.wait4(process.pid, 0)
            process.returncode = os.waitstatus_to_exitcode(status)
    require(process.returncode == 0, f"The fixed metrics command failed (exit {process.returncode}).")
    require(usage.ru_maxrss > 0, "Linux did not report a positive peak RSS for this process.")
    return {"at_ms": start_ms, "duration_ms": max(1, (end - start + 999_999) // 1_000_000),
            "memory_bytes": int(usage.ru_maxrss) * 1024}


def plain_engine():
    value = ENGINE.lstat()
    require(not ENGINE.parent.is_symlink() and stat.S_ISREG(value.st_mode)
            and value.st_nlink == 1 and value.st_size > 0 and os.access(ENGINE, os.X_OK),
            "Expected this trusted checkout's regular executable build/engine.")
    return value


def check_build_destination():
    root = ENGINE.parent
    if not root.exists() and not root.is_symlink():
        return
    require(stat.S_ISDIR(root.lstat().st_mode), "Build output must be a plain checkout directory.")

    def raise_walk(error):
        raise error

    visits = 0
    for path, dirs, files in os.walk(root, followlinks=False, onerror=raise_walk):
        for name in dirs:
            visits += 1
            require(visits <= MAX_BUILD_ENTRIES and stat.S_ISDIR((Path(path) / name).lstat().st_mode),
                    "Build output contains a linked directory or exceeds its entry limit.")
        for name in files:
            visits += 1
            value = (Path(path) / name).lstat()
            require(visits <= MAX_BUILD_ENTRIES and stat.S_ISREG(value.st_mode) and value.st_nlink == 1,
                    "Build output contains a linked or special file, or exceeds its entry limit.")


def capture_build(project_root, task):
    require(project_root.resolve(strict=True) == ROOT and not (ROOT / "Makefile").is_symlink()
            and (ROOT / "Makefile").is_file(),
            "Build metrics may only run the Makefile of this trusted Mossrail checkout.")
    check_build_destination()
    with tempfile.TemporaryDirectory(prefix="mossrail-build-metrics-") as tmp:
        metrics = process_sample([MAKE, "-j2", "--no-print-directory", "build/engine"],
                                 cwd=ROOT, scratch=Path(tmp), timeout=MAX_BUILD_SECONDS)
    return {"task": task, "kind": "build", **metrics, "executable_bytes": plain_engine().st_size}


def verify_telemetry(output, frames):
    source = output / "telemetry.json"
    require(stat.S_ISDIR(output.lstat().st_mode), "Expected the engine's disposable telemetry directory.")
    info = source.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= MAX_TELEMETRY_BYTES,
            "Missing, linked or over-budget headless telemetry.")
    with source.open("rb") as stream:
        raw = stream.read(MAX_TELEMETRY_BYTES + 1)
    require(0 < len(raw) <= MAX_TELEMETRY_BYTES, "Engine telemetry exceeds its byte limit.")
    value = json.loads(raw)
    require(type(value) is dict and type(value.get("version")) is int and value["version"] == 1
            and value.get("visual_diagnostics") is False and type(value.get("frame_count")) is int
            and value["frame_count"] == frames and type(value.get("frames")) is list
            and len(value["frames"]) == frames, "Engine telemetry does not match the requested headless frame count.")
    require(all(type(row) is dict and type(row.get("frame")) is int and row["frame"] == index
                for index, row in enumerate(value["frames"])),
            "Engine telemetry does not contain a complete contiguous frame sequence.")
    return len(value["frames"])


def capture_runtime(engine, project, frames, task):
    require(engine.resolve(strict=True) == ENGINE, "Runtime metrics only run this trusted checkout's build/engine.")
    plain_engine()
    project = project.resolve(strict=True)
    require(project.is_dir() or (project.is_file() and project.suffix in {".json", ".toml"}),
            "Supply a trusted local project directory or JSON/TOML project file.")
    with tempfile.TemporaryDirectory(prefix="mossrail-runtime-metrics-") as tmp:
        scratch = Path(tmp)
        output = scratch / "experiment"
        command = [str(ENGINE), "--project", str(project), "--headless", "1",
                   "--frames", str(frames), "--out", str(output)]
        metrics = process_sample(command, cwd=scratch, scratch=scratch, timeout=MAX_RUNTIME_SECONDS)
        measured_frames = verify_telemetry(output, frames)
    return {"task": task, "kind": "runtime", **metrics, "frames": measured_frames}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    command = parser.add_subparsers(dest="action", required=True)
    build = command.add_parser("build", allow_abbrev=False, help="Measure a fixed native build in this checkout")
    build.add_argument("project_root", type=Path)
    runtime = command.add_parser("runtime", allow_abbrev=False, help="Measure an actual headless run")
    runtime.add_argument("engine", type=Path)
    runtime.add_argument("project", type=Path)
    runtime.add_argument("--frames", type=int, required=True)
    for sub in (build, runtime):
        sub.add_argument("--task", required=True)
    args = parser.parse_args(argv)
    try:
        require(sys.platform == "linux" and hasattr(os, "wait4"), "This metrics capture requires Linux wait4.")
        require(TASK.fullmatch(args.task), "Supply a short ASCII task identifier.")
        if args.action == "build":
            row = capture_build(args.project_root, args.task)
        else:
            require(1 <= args.frames <= MAX_FRAMES, "Runtime capture requires between 1 and 3600 frames.")
            row = capture_runtime(args.engine, args.project, args.frames, args.task)
    except (OSError, ValueError, RecursionError) as exc:
        reason = str(exc) if isinstance(exc, CaptureError) else "Cannot capture bounded local metrics."
        print(f"mossrail metrics capture: {reason}", file=sys.stderr)
        return 2
    print(json.dumps({"schema": SCHEMA, "events": [row]}, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
