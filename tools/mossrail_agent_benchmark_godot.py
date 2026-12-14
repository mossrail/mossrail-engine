"""Scoped parity and end-to-end timings for a common native navigation workload."""
from hashlib import sha256
import heapq
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic_ns

SOURCE = Path(__file__).resolve().parents[1]
_GODOT = (Path("/opt/godot/4.7.2/Godot_v4.7.2-stable_linux.x86_64"),
          Path("/usr/bin/godot4"), Path("/usr/bin/godot"))
_REPETITIONS = 2


def _json(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()


def _cases():
    # Fixed authored maze: two staggered inner walls, shared movement and cost
    # conventions taken from the existing tests/godot-nav oracle.
    g = ["".join("#" if ((x == 7 and y not in (0, 14)) or (x == 16 and y not in (3, 19)))
                 else "." for x in range(24)) for y in range(20)]
    def case(rows, a, b, diag):
        return {"grid": rows, "start": a, "goal": b, "diagonal": diag}
    return [
        case(g, [0, 1], [23, 18], "never"),
        case(g, [0, 1], [23, 18], "no_corner_cut"),
        case(g, [22, 1], [2, 18], "never"),
        case([".#", "#."], [0, 0], [1, 1], "no_corner_cut"),
        case(["...#.", "...#.", "...#."], [0, 0], [4, 2], "never"),
        case(g, [8, 7], [8, 7], "no_corner_cut"),
    ]


def _valid(grid, x, y):
    return 0 <= y < len(grid) and 0 <= x < len(grid[0]) and grid[y][x] == "."


def _edge(case, current, next_pos):
    x, y = current
    nx, ny = next_pos
    dx, dy = abs(nx - x), abs(ny - y)
    g = case["grid"]
    if max(dx, dy) != 1 or not _valid(g, nx, ny):
        return 0
    if dx and dy:
        if case["diagonal"] == "never" or not (_valid(g, x, ny) and _valid(g, nx, y)):
            return 0
        return 1414
    return 1000


def _oracle(case):
    a, b = tuple(case["start"]), tuple(case["goal"])
    minimum = {a: 0}
    queue = [(0, a)]
    while queue:
        cost, position = heapq.heappop(queue)
        if minimum[position] != cost:
            continue
        if position == b:
            return True, cost
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                target = (position[0] + dx, position[1] + dy)
                edge = _edge(case, position, target)
                if edge and cost + edge < minimum.get(target, 1 << 30):
                    minimum[target] = cost + edge
                    heapq.heappush(queue, (cost + edge, target))
    return False, 0


def _id(path):
    with path.open("rb") as stream:
        import hashlib
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _run(cmd, home):
    start = monotonic_ns()
    result = subprocess.run([str(word) for word in cmd], cwd=home,
                            env={"HOME": str(home), "XDG_DATA_HOME": str(home / "data"),
                                 "XDG_CONFIG_HOME": str(home / "config"),
                                 "XDG_CACHE_HOME": str(home / "cache"), "LC_ALL": "C",
                                 "PATH": "/usr/bin:/bin", "GODOT_SILENCE_ROOT_WARNING": "1"},
                            timeout=12, capture_output=True, text=True)
    elapsed = monotonic_ns() - start
    if result.returncode or len(result.stdout) > 512 * 1024:
        raise ValueError("runtime invocation failed")
    return result.stdout, elapsed


def _native(out, case):
    row = json.loads(out)
    found, cost, route = row["found"], row["cost"], row["cells"]
    if type(found) is not bool or type(cost) is not int or type(route) is not list:
        raise ValueError("malformed native result")
    if found:
        edges = [_edge(case, a, b) for a, b in zip(route, route[1:])]
        if not route or route[0] != case["start"] or route[-1] != case["goal"] or not all(edges) or sum(edges) != cost:
            raise ValueError("native path does not warrant its reported cost")
    elif route:
        raise ValueError("unreachable path has cells")
    return found, cost


def _godot(out):
    line = next((x[7:] for x in out.splitlines() if x.startswith("ORACLE:")), None)
    if line is None:
        raise ValueError("Godot navigation oracle missing")
    rows = json.loads(line)
    if (not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], list)
            or len(rows[0]) != 2 or type(rows[0][0]) is not bool or type(rows[0][1]) is not int):
        raise ValueError("malformed Godot result")
    return tuple(rows[0])


def _summary(values):
    return {"samples": len(values), "min_ns": min(values),
            "median_ns": int(statistics.median(values)), "max_ns": max(values)}


def run(root, engine, temp):
    """Compare only navigation results and whole invocation costs; never rank full engines."""
    report = {"schema": "mossrail.agent-benchmark-godot/v1", "status": "unavailable",
              "subsystem": "2d-grid-shortest-path", "agent_task_equivalence": False,
              "timing_scope": "one new headless process per query in each engine; startup, parsing and path included",
              "algorithm_only_timing": False, "engine_quality_ranking": False}
    # Explicit configured path is operator trust, never inferred from project data.
    explicit = os.environ.get("GODOT")
    candidates = (Path(explicit),) if explicit else _GODOT
    godot = next((p.resolve() for p in candidates if p.is_absolute() and p.is_file() and os.access(p, os.X_OK)), None)
    if godot is None:
        return {**report, "reason": "no configured or known local Godot executable"}
    if Path(root).resolve() != SOURCE:
        return {**report, "reason": "benchmark accepts only the installed trusted oracle fixture"}
    if not engine:
        return {**report, "reason": "no native Mossrail engine provided"}
    native = Path(engine).resolve()
    if not native.is_file() or not os.access(native, os.X_OK):
        return {**report, "reason": "native Mossrail executable unavailable"}
    cases = _cases()
    rows, times_native, times_godot = [], [], []
    try:
        with TemporaryDirectory(prefix="mossrail-godot-parity-", dir=temp) as scratch:
            base = Path(scratch)
            project = base / "godot"
            shutil.copytree(SOURCE / "tests/godot-nav", project)
            script = project / "oracle.gd"
            version, _ = _run([godot, "--version"], base)
            version = version.strip()
            if not version.startswith("4."):
                return {**report, "reason": "Godot 4 AStarGrid2D is required"}
            for i, case in enumerate(cases):
                input_native = base / "mossrail.json"
                input_godot = base / "godot.json"
                input_native.write_bytes(_json(case))
                input_godot.write_bytes(_json([case]))
                commands = ([native, "navigation", "path", input_native],
                            [godot, "--headless", "--path", project, "--script", "oracle.gd", "--", input_godot])
                expected = _oracle(case)
                records = [[], []]
                times = [[], []]
                for repetition in range(_REPETITIONS):
                    order = (0, 1) if (i + repetition) % 2 == 0 else (1, 0)
                    for side in order:
                        stdout, elapsed = _run(commands[side], base)
                        records[side].append(_native(stdout, case) if side == 0 else _godot(stdout))
                        times[side].append(elapsed)
                if any(row != expected for side in records for row in side):
                    return {**report, "status": "failed", "reason": "independent oracle mismatch", "case": i}
                times_native.extend(times[0])
                times_godot.extend(times[1])
                rows.append({"case": i, "input_sha256": sha256(_json(case)).hexdigest(),
                             "reachable": expected[0], "cost": expected[1], "diagonal": case["diagonal"],
                             "mossrail": _summary(times[0]), "godot": _summary(times[1])})
            identity = {"godot_version": version, "godot_sha256": _id(godot),
                        "mossrail_sha256": _id(native), "godot_oracle_sha256": _id(script)}
    except (OSError, ValueError, IndexError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        return {**report, "status": "failed", "reason": type(exc).__name__, "matched_cases_before_failure": len(rows)}
    return {**report, "status": "passed", "identity": identity, "check": "independent Dijkstra and native path witness",
            "matched_cases": len(rows), "repetitions_per_case": _REPETITIONS, "cases": rows,
            "mossrail": _summary(times_native), "godot": _summary(times_godot)}
