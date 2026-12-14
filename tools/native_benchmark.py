#!/usr/bin/env python3
"""Run the version 1 trusted native-engine benchmark catalog."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import resource
import stat
import statistics
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "fixtures/native-benchmark-v1.json"
MAX_SPEC = 8 * 1024
MAX_OUTPUT = 16 * 1024 * 1024
MAX_FILE = 128 * 1024 * 1024
LIMIT_SECONDS = 10
CATALOG = {
    "navigation-clareira": ("fixtures/navigation/clareira-grid.json", ("navigation", "path")),
    "physics-sensors": ("fixtures/physics-query/sensors.json", ("physics-query",)),
    "ronda-neon-replay": ("demos/portable/ronda-neon", ()),
}


class BenchError(ValueError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def require(condition, code):
    if not condition:
        raise BenchError(code)


def regular_file(path):
    handle = open(path, "rb", opener=lambda f, flags: os.open(f, flags | os.O_NONBLOCK))
    if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
        handle.close()
        raise BenchError("MR_BENCH_FILE")
    return handle


def bounded(path, maximum):
    with regular_file(path) as handle:
        data = handle.read(maximum + 1)
    require(len(data) <= maximum, "MR_BENCH_LIMIT")
    return data


def tracked(path):
    h = hashlib.sha256()
    so_far = 0
    with regular_file(path) as handle:
        while block := handle.read(65536):
            so_far += len(block)
            require(so_far <= MAX_FILE, "MR_BENCH_LIMIT")
            h.update(block)
    return {"sha256": h.hexdigest(), "bytes": so_far}


def fixture_report(path):
    require(not path.is_symlink(), "MR_BENCH_FIXTURE")
    if path.is_file():
        info = tracked(path)
        return {**info, "files": 1}
    require(path.is_dir(), "MR_BENCH_FIXTURE")
    manifest = []
    for child in sorted(path.rglob("*")):
        require(not child.is_symlink(), "MR_BENCH_FIXTURE")
        if child.is_dir():
            continue
        info = tracked(child)
        manifest.append([child.relative_to(path).as_posix(), info["sha256"], info["bytes"]])
        require(len(manifest) <= 256, "MR_BENCH_LIMIT")
    size = sum(row[2] for row in manifest)
    require(0 < size <= MAX_FILE, "MR_BENCH_LIMIT")
    return {"sha256": hashlib.sha256(canonical(manifest)).hexdigest(), "files": len(manifest), "bytes": size}


def unique(items):
    obj = {}
    for key, value in items:
        require(key not in obj, "MR_BENCH_JSON")
        obj[key] = value
    return obj


def invalid_constant(_):
    raise BenchError("MR_BENCH_JSON")


def decode(data):
    return json.loads(data.decode("utf-8"), object_pairs_hook=unique, parse_constant=invalid_constant)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def load_suite(path):
    cfg = decode(bounded(path, MAX_SPEC))
    require(type(cfg) is dict and cfg.keys() == {"version", "repetitions", "cases"}, "MR_BENCH_SUITE")
    require(type(cfg["version"]) is int and cfg["version"] == 1, "MR_BENCH_VERSION")
    require(type(cfg["repetitions"]) is int and 2 <= cfg["repetitions"] <= 7, "MR_BENCH_SUITE")
    cases = cfg["cases"]
    require(type(cases) is list and 1 <= len(cases) <= len(CATALOG), "MR_BENCH_SUITE")
    seen = set()
    for case in cases:
        require(type(case) is dict and case.keys() == {"id", "expected_sha256"}, "MR_BENCH_SUITE")
        case_id, expected = case["id"], case["expected_sha256"]
        require(type(case_id) is str and case_id in CATALOG and case_id not in seen, "MR_BENCH_CASE")
        require(type(expected) is str and re.fullmatch("[0-9a-f]{64}", expected), "MR_BENCH_SUITE")
        seen.add(case_id)
    return cfg


def cap_file_size():
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_OUTPUT, MAX_OUTPUT))


def execute(engine, case_id, work):
    rel, args = CATALOG[case_id]
    fixture = ROOT / rel
    stdout = work / "stdout"
    stderr = work / "stderr"
    command = [str(engine), *args, str(fixture)]
    payload = stdout
    if case_id == "ronda-neon-replay":
        out = work / "output"
        payload = out / "telemetry.json"
        command = [str(engine), "--project", str(fixture), "--input", str(fixture / "input.json"),
                   "--frames", "200", "--headless", "1", "--out", str(out)]
    with stdout.open("wb") as sink, stderr.open("wb") as err:
        start = time.monotonic_ns()
        result = subprocess.run(command, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=sink, stderr=err,
                                shell=False, check=False, timeout=LIMIT_SECONDS, preexec_fn=cap_file_size)
        wall = time.monotonic_ns() - start
    require(result.returncode == 0, "MR_BENCH_ENGINE")
    data = decode(bounded(payload, MAX_OUTPUT))
    require(isinstance(data, dict), "MR_BENCH_JSON")
    proof = {}
    if case_id == "navigation-clareira":
        proof = {"found": data["found"], "cost": data["cost"], "cells": len(data["cells"])}
    elif case_id == "physics-sensors":
        proof = {"queries": len(data["results"]), "nearest_hit": data["results"][-1]["id"]}
    else:
        proof = {"frames": data["frame_count"], "goal": data["frames"][-1]["goal"],
                 "fps": data["fps"], "first_goal_tick":
                 next((f["frame"] for f in data["frames"] if f["goal"]), None)}
    return hashlib.sha256(canonical(data)).hexdigest(), proof, wall


def run_suite(engine, cfg):
    binary = tracked(engine)
    system = {"os": platform.system(), "release": platform.release(), "architecture": platform.machine(),
              "logical_cpus": os.cpu_count()}
    cases = []
    invocations = 0
    with tempfile.TemporaryDirectory(prefix="mossrail-native-bench-") as ws:
        for case in cfg["cases"]:
            case_id = case["id"]
            expected = case["expected_sha256"]
            result = {"id": case_id, "expected_sha256": expected, "ok": False}
            cases.append(result)
            try:
                result["fixture"] = fixture_report(ROOT / CATALOG[case_id][0])
                observations = []
                for _ in range(cfg["repetitions"]):
                    with tempfile.TemporaryDirectory(prefix=case_id + "-", dir=ws) as work:
                        observations.append(execute(engine, case_id, Path(work)))
                        invocations += 1
                hashes = [o[0] for o in observations]
                timing = [o[2] for o in observations]
                consistent = len(set(hashes)) == 1
                result.update({"deterministic": consistent, "observed_sha256": list(dict.fromkeys(hashes)),
                               "proof": observations[0][1], "wall_ns": {"samples": timing, "min": min(timing),
                                                                   "median": int(statistics.median(timing)),
                                                                   "max": max(timing)}})
                result["ok"] = consistent and hashes[0] == expected
                if not result["ok"]:
                    result["diagnostic"] = {"code": "MR_BENCH_REGRESSION" if consistent else "MR_BENCH_NONDETERMINISTIC"}
            except (BenchError, OSError, ValueError, RecursionError, KeyError, IndexError, TypeError,
                    subprocess.SubprocessError) as err:
                result["diagnostic"] = {"code": err.code if isinstance(err, BenchError) else
                                        "MR_BENCH_TIMEOUT" if isinstance(err, subprocess.TimeoutExpired) else
                                        "MR_BENCH_IO" if isinstance(err, OSError) else "MR_BENCH_OUTPUT"}
    return {"version": 1, "ok": all(case["ok"] for case in cases),
            "suite_sha256": hashlib.sha256(canonical(cfg)).hexdigest(), "engine": binary,
            "environment": system, "repetitions": cfg["repetitions"], "cases": cases,
            "native_invocations_succeeded": invocations,
            "passed_cases": sum(case["ok"] for case in cases)}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--engine", required=True, type=Path, help="trusted native executable")
    cli.add_argument("--suite", type=Path, default=SUITE)
    args = cli.parse_args()
    try:
        cfg = load_suite(args.suite)
        report = run_suite(args.engine.resolve(), cfg)
        code = 0 if report["ok"] else 1
    except (BenchError, OSError, ValueError, RecursionError) as err:
        diag = err.code if isinstance(err, BenchError) else ("MR_BENCH_IO" if isinstance(err, OSError)
                                                              else "MR_BENCH_JSON")
        report = {"version": 1, "ok": False, "diagnostic": {"code": diag}}
        code = 2
    print(json.dumps(report, separators=(",", ":"), allow_nan=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
