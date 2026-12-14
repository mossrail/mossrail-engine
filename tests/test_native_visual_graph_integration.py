#!/usr/bin/env python3
"""Integration gate: optional graph consumes the same frames as native telemetry."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ARGS = argparse.ArgumentParser(description=__doc__)
ARGS.add_argument("engine", nargs="?", type=Path, default=ROOT / "build/engine")
ARGS.add_argument("--native-only", action="store_true", help="Do not start Node for independent Web comparison")
OPTIONS = ARGS.parse_args()
ENGINE = OPTIONS.engine.resolve()
DEMO = ROOT / "demos/portable/ronda-neon"
GRAPH = ROOT / "fixtures/visual-script/ronda-neon.json"
HOST = ROOT / "tools/portable_runtime/visual-script-host.js"
PROJECT = DEMO / "project.json"
INPUT = DEMO / "input.json"

def invoke(*args, error=None):
    done = subprocess.run([ENGINE, *map(str, args)], cwd=ROOT, capture_output=True,
                          text=True, timeout=35, check=False)
    assert done.returncode == (1 if error else 0), (args, done.returncode, done.stdout, done.stderr)
    if error:
        assert error in done.stderr, done.stderr
    return done

def run(destination, n, *args, error=None):
    return invoke("--project", PROJECT, "--input", INPUT, "--frames", n,
                  "--out", destination, *args, error=error)

with tempfile.TemporaryDirectory() as temp:
    scratch = Path(temp)
    invoke("--validate", PROJECT, "--input", INPUT, "--visual-graph", GRAPH)
    stock = scratch / "stock"
    observed = scratch / "observed"
    run(stock, 200, "--headless", 1, "--ecs", 1)
    run(observed, 200, "--headless", 1, "--ecs", 1, "--visual-graph", GRAPH)
    for name in ("telemetry.json", "world.ecs.json"):
        assert (stock / name).read_bytes() == (observed / name).read_bytes(), name
    assert not (stock / "visual-graph.json").exists()
    snapshot = json.loads((observed / "visual-graph.json").read_text())
    assert snapshot == {
        "last_frame": 199, "total_signals": 1,
        "state": {"briefed": True, "completed": True, "goal_frame": 178, "steps_walked": 9},
        "recent_signals": [{"event_index": 0, "frame": 178, "signal": "objective_complete",
                            "payload": {"frame": 178, "step_events": 9}}],
    }, snapshot

    # Independent Web JS implementation driven by the actual native frame reports.
    js = """
const fs = require('node:fs');
const {connect} = require(process.argv[1]);
const state = connect(JSON.parse(fs.readFileSync(process.argv[2], 'utf8')));
for(const frame of JSON.parse(fs.readFileSync(process.argv[3], 'utf8')).frames) state.observeFrame(frame);
console.log(JSON.stringify(state.inspect()));
"""
    if not OPTIONS.native_only:
        oracle = subprocess.run(["node", "-e", js, HOST, GRAPH, observed / "telemetry.json"],
                                capture_output=True, text=True, check=True, timeout=20)
        assert json.loads(oracle.stdout) == snapshot

    # Observer does not alter the existing renderer or mixer.
    render = scratch / "render"
    observed_render = scratch / "render-observed"
    run(render, 40, "--capture", 1, "--scale", 1)
    run(observed_render, 40, "--capture", 1, "--scale", 1, "--visual-graph", GRAPH)
    for name in ("screenshot.png", "animation.gif", "audio.wav", "telemetry.json"):
        assert (render / name).read_bytes() == (observed_render / name).read_bytes(), name
    early = json.loads((observed_render / "visual-graph.json").read_text())
    assert early["state"]["briefed"] and not early["state"]["completed"]

    invalid = scratch / "invalid.json"
    raw = json.loads(GRAPH.read_text())
    raw["events"]["goal"]["args"]["frame"] = "bool"
    invalid.write_text(json.dumps(raw))
    invoke("--validate", PROJECT, "--visual-graph", invalid, error="GRAPH_")
    invoke("--validate", PROJECT, "--visual-graph", GRAPH.with_name("harvest.json"),
           error="GRAPH_NATIVE_BINDING")
    failed = scratch / "failed"
    run(failed, 3, "--headless", 1, "--visual-graph", invalid, error="GRAPH_")
    assert not failed.exists()
    saves = scratch / "saves"
    run(failed, 3, "--headless", 1, "--save-root", saves, "--save-slot", "slot",
        "--visual-graph", GRAPH, error="GRAPH_SAVE")
    assert not failed.exists() and not saves.exists()
    before = (observed / "visual-graph.json").read_bytes()
    run(observed, 3, "--headless", 1, "--visual-graph", GRAPH, error="GRAPH_OUTPUT")
    assert (observed / "visual-graph.json").read_bytes() == before

print("native visual graph: 200 unchanged frames, identical ECS; one objective at tick 178, identical PNG/GIF/WAV and fail-closed checks" +
      ("" if OPTIONS.native_only else "; independent Web-oracle match"))
