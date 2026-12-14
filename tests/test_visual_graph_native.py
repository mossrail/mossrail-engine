#!/usr/bin/env python3
"""Native graph differential checks and optional engine-entry Ronda integration."""
from __future__ import annotations
import argparse
import copy
import json
import pathlib
import random
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
FIX = ROOT / "fixtures/visual-script"
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_visual_script import Graph, GraphError  # noqa: E402


def invoke(driver, path, command, data=None, code=0):
    p = subprocess.run([str(driver), str(path), *command], input=data, capture_output=True,
                       text=True, check=False, timeout=8, cwd=ROOT)
    assert p.returncode == code, (p.returncode, p.stdout, p.stderr)
    return [json.loads(line) for line in p.stdout.splitlines()]


def compare(driver, path):
    graph = Graph(json.loads(path.read_text()))
    expected = graph.inspect()
    expected.pop("revision")
    assert invoke(driver, path, ["inspect"]) == [expected]
    rng = random.Random(20261212)
    for _ in range(32):
        args = [dict(event="harvest", args={"count": rng.randrange(-3, 9), "plant": f"ipê🌱{i}"})
                for i in range(19)]
        steps = rng.randrange(1, 600)
        options = dict(max_steps=steps, trace_limit=rng.randrange(0, 200))
        request = json.dumps(dict(inputs=args, **options))
        try:
            wanted = graph.run(args, **options)
            wanted.pop("revision")
        except GraphError as exc:
            assert invoke(driver, path, ["run"], request, code=2) == [exc.diagnostic]
        else:
            assert invoke(driver, path, ["run"], request) == [wanted]
    request = json.dumps(dict(inputs=[dict(event="harvest", args=dict(count=2, plant="a"))],
                              state=dict(seeds=2147483647, opened=False, left=0)))
    error, = invoke(driver, path, ["run"], request, code=2)
    assert error["code"] == "GRAPH_RANGE", error


def malformed(driver, tmp):
    path = tmp / "bad.json"
    graph = json.loads((FIX / "harvest.json").read_text())
    for edit, expected in [
        (lambda g: g["events"]["harvest"]["nodes"]["has_more"].update(condition={"const": 1}), "GRAPH_TYPE"),
        (lambda g: g["events"]["harvest"]["nodes"]["done"].update(op="jump", next="done"), "GRAPH_NO_EXIT"),
        (lambda g: g["events"]["harvest"]["nodes"].update(ghost={"op": "stop"}), "GRAPH_UNREACHABLE"),
        (lambda g: g["events"]["harvest"]["nodes"]["open"].update(next="missing"), "GRAPH_REFERENCE"),
    ]:
        test = copy.deepcopy(graph)
        edit(test)
        path.write_text(json.dumps(test))
        diagnostic, = invoke(driver, path, ["inspect"], code=2)
        assert diagnostic["code"] == expected, diagnostic
    for text, expected in [
        ('{"schema": 1, "schema": 1}', "GRAPH_INPUT"),
        ('{"sub":[{"inside":{"same": 1,"same": 2}}]}', "GRAPH_INPUT"),
        (" " * (256*1024+1), "GRAPH_LIMIT"),
        ("[" * 256 + "0" + "]" * 256, "GRAPH_LIMIT"),
    ]:
        path.write_text(text)
        diagnostic, = invoke(driver, path, ["inspect"], code=2)
        assert diagnostic["code"] == expected, diagnostic


def adapter(driver):
    path = FIX / "ronda-neon.json"
    def frame(tick, *events):
        return {"frame": tick, "events": events}
    events = [
        frame(1), frame(0, {"type": "goal"}),
        frame(1, {"type": "interact", "actor": "keeper"}, {"type": "goal"}),
        frame(2, {"type": "goal"}), "reset", frame(0, {"type": "step"}),
    ]
    rows = invoke(driver, path, ["session"], "\n".join(map(json.dumps, events)))
    assert rows[0]["diagnostic"]["code"] == "GRAPH_NATIVE_FRAME"
    assert rows[0]["preserved"]["last_frame"] == -1
    assert rows[1]["state"]["completed"] is False
    assert rows[2]["state"]["completed"] is True
    assert rows[3]["total_signals"] == 1 and rows[3]["recent_signals"][0]["frame"] == 1
    assert rows[4]["last_frame"] == -1 and rows[4]["total_signals"] == 0
    assert rows[5]["state"]["steps_walked"] == 1
    batch = frame(0, {"type": "interact", "actor": "keeper"}, {"type": "goal"})
    failure, = invoke(driver, path, ["session", "4"], json.dumps(batch))
    assert failure["diagnostic"]["code"] == "GRAPH_BUDGET"
    assert failure["preserved"]["state"]["briefed"] is False
    assert failure["preserved"]["total_signals"] == 0


def integrated(engine, tmp):
    env = ROOT / "demos/portable/ronda-neon"
    input_path = env / "input.json"
    native_args = [str(engine), "--project", str(env), "--frames", "200", "--headless", "1",
                   "--input", str(input_path)]
    native = tmp / "graph"
    standard = tmp / "standard"
    for opts in (["--out", str(standard)], ["--out", str(native), "--visual-graph", str(FIX / "ronda-neon.json")]):
        subprocess.run([*native_args, *opts], check=True, cwd=ROOT, capture_output=True, timeout=20)
    selected = json.loads((native / "visual-graph.json").read_bytes())
    exact = {"last_frame":199, "total_signals":1,
             "state":{"briefed":True,"completed":True,"goal_frame":178,"steps_walked":9},
             "recent_signals":[{"event_index":0,"signal":"objective_complete","frame":178,
                                "payload":{"frame":178,"step_events":9}}]}
    assert selected == exact, selected
    original = json.loads((standard / "telemetry.json").read_bytes())
    written = json.loads((native / "telemetry.json").read_bytes())
    assert original["frames"] == written["frames"]
    turns = [f["frame"] for f in written["frames"] if any(e["type"] == "goal" for e in f["events"])]
    assert turns == [178], turns


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("driver", type=pathlib.Path)
    options.add_argument("--engine", type=pathlib.Path)
    args = options.parse_args()
    with tempfile.TemporaryDirectory(prefix="mossrail-visual-native-") as temp:
        tmp = pathlib.Path(temp)
        compare(args.driver.resolve(), FIX / "harvest.json")
        malformed(args.driver.resolve(), tmp)
        adapter(args.driver.resolve())
        if args.engine:
            integrated(args.engine.resolve(), tmp)
    print("OK native graph: Python/C++ parity, malformed inputs, frame atomicity" +
          (", 200 engine frames and exact Ronda Neon signal" if args.engine else ""))


if __name__ == "__main__":
    main()
