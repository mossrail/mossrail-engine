#!/usr/bin/env python3
"""Headless, same-fixture A* comparison. See BENCHMARK.md for interpretation."""
import argparse
from collections import deque
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "tools/benchmark-nav"
N = 96


def fixture():
    # Fixed arithmetic generator so the fixture also survives Python upgrades.
    state = 725092

    def random(n):
        nonlocal state
        state = (1664525 * state + 1013904223) % (1 << 32)
        return (state >> 8) % n

    scenarios = []
    for name, obstacles in [("open", 0), ("obstacles", 23), ("partition", 12)]:
        grid = [["#" if random(100) < obstacles else "." for _ in range(N)] for _ in range(N)]
        if name == "partition":
            for row in grid:
                row[N // 2] = "#"
        queries = []
        for i in range(120):
            left = random(N // 2 - 1)
            right = N // 2 + 1 + random(N // 2 - 1)
            a, b = (right, left) if i % 3 == 0 else (left, right)
            y, z = random(N), random(N)
            if name == "partition" and i % 5 == 0:
                b = random(N // 2 - 1) if a < N // 2 else N // 2 + 1 + random(N // 2 - 1)
            grid[y][a] = grid[z][b] = "."
            queries.append([a, y, b, z])
        scenarios.append(dict(id=name, grid=["".join(row) for row in grid], queries=queries))
    return scenarios


def bfs(rows, q):
    sx, sy, gx, gy = q
    frontier = deque([(sx, sy, 0)])
    seen = {(sx, sy)}
    while frontier:
        x, y, depth = frontier.popleft()
        if (x, y) == (gx, gy):
            return [True, depth * 1000]
        for a, b in [(x+1, y), (x-1, y), (x, y+1), (x, y-1)]:
            if 0 <= a < N and 0 <= b < N and (a, b) not in seen and rows[b][a] == ".":
                seen.add((a, b))
                frontier.append((a, b, depth + 1))
    return [False, 0]


def command(args, env, timeout=90):
    result = subprocess.run(args, text=True, capture_output=True, env=env, timeout=timeout, cwd=ROOT)
    if result.returncode != 0:
        raise RuntimeError(f"{args[0]} exited {result.returncode}\n{result.stdout}\n{result.stderr}")
    return result.stdout.strip()


def decode(data):
    lines = [line[6:] for line in data.splitlines() if line.startswith("BENCH:")]
    if len(lines) != 1:
        raise RuntimeError(f"expected exactly one BENCH record, got {len(lines)}")
    return json.loads(lines[0])


def benchmark(args):
    paths = [ROOT / "navigation/grid.cpp", ROOT / "navigation/grid.hpp", ROOT / "core/types.hpp",
             HARNESS / "oficina.cpp", HARNESS / "godot/bench.gd", Path(__file__).resolve()]
    flags = ["-O2", "-DNDEBUG", "-std=c++20", "-I.", "-isystem", "third_party"]
    cases = fixture()
    content = json.dumps(cases, separators=(",", ":")).encode()
    expected = [[bfs(c["grid"], q) for q in c["queries"]] for c in cases]
    batches = {k:[[] for _ in cases] for k in ("oficina","oficina_prefer_goal","godot")}
    with tempfile.TemporaryDirectory(prefix="oficina-bench-") as tmp:
        tmp = Path(tmp)
        env = os.environ | {"XDG_CACHE_HOME": str(tmp / "cache"), "GODOT_SILENCE_ROOT_WARNING": "1"}
        (tmp / "cache").mkdir()
        shutil.copytree(HARNESS / "godot", tmp / "godot", ignore=shutil.ignore_patterns(".godot"))
        (tmp / "fixture.json").write_bytes(content)
        command([args.cxx, *flags, str(HARNESS / "oficina.cpp"), "navigation/grid.cpp", "-o", str(tmp / "bench")], env)
        tools = {
            "oficina": [str(tmp / "bench"), str(tmp / "fixture.json")],
            "oficina_prefer_goal": [str(tmp / "bench"), str(tmp / "fixture.json"), "prefer_goal"],
            "godot": [args.godot, "--headless", "--path", str(tmp / "godot"), "--script", "bench.gd", "--", str(tmp / "fixture.json")],
        }
        versions = {"compilador": command([args.cxx, "--version"], env).splitlines()[0],
                    "godot": command([args.godot, "--version"], env)}
        for launch in range(args.launches):
            for engine in list(tools)[::1 if launch % 2 == 0 else -1]:
                observations = decode(command(tools[engine], env))
                if len(observations) != len(cases):
                    raise RuntimeError(f"{engine}: missing cases")
                for index, (observed, case) in enumerate(zip(observations, cases)):
                    if observed["id"] != case["id"] or observed["keys"] != expected[index]:
                        raise RuntimeError(f"{engine}/{case['id']}: methods disagree with BFS")
                    samples = observed["times_ns"]
                    if len(samples) != 5 or any(not isinstance(n, int) or n <= 0 for n in samples):
                        raise RuntimeError(f"{engine}/{case['id']}: malformed timers")
                    batches[engine][index].extend(samples)
    results = []
    for index, case in enumerate(cases):
        metrics = {}
        for engine, values in batches.items():
            samples = values[index]
            metrics[engine] = dict(median_ms_per_batch=statistics.median(samples)/1e6,
                                   min_ms_per_batch=min(samples)/1e6, max_ms_per_batch=max(samples)/1e6,
                                   raw_batch_ns=samples)
        results.append(dict(id=case["id"], queries=len(case["queries"]),
                            reachable=sum(k[0] for k in expected[index]), engines=metrics))
    return {
        "schema": "oficina.benchmark.navigation/v2",
        "scope": "A* cardinal, 96x96, prepared map, path result; timings include the native/script call boundary",
        "fixture_sha256": hashlib.sha256(content).hexdigest(),
        "source_sha256": {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
        "compiler_flags": flags,
        "versions": versions,
        "machine": {"platform": platform.platform(), "architecture":platform.machine(),
                    "logical_cpus":os.cpu_count()},
        "launches_per_engine": args.launches,
        "warmup_batches_per_launch": 2,
        "timed_batches_per_launch": 5,
        "results": results,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--godot", default=os.environ.get("GODOT", "godot"))
    p.add_argument("--cxx", default=os.environ.get("CXX", "g++"))
    p.add_argument("--launches", type=int, choices=range(1, 10), default=3, metavar="1-9")
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    result = benchmark(args)
    serialized = json.dumps(result, indent=2) + "\n"
    if args.out:
        args.out.write_text(serialized)
    else:
        print(serialized, end="")


if __name__ == "__main__":
    main()
