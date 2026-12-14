#!/usr/bin/env python3
"""Exercise bounded scene and rigid probe results against the real native CLI."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_bounded_engine import (  # noqa: E402
    Limits, RunnerError, native_value, prepare_rigid_preview, prepare_scene, run_engine,
)

ENGINE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "build/engine"
PROBE = {
    "config": {"gravity": [0, 0], "substeps": 1, "hz": 60, "speed_limit": 20000},
    "bodies": [
        {"id": 1, "box": [0, 0, 5, 5], "velocity": [60, 0], "layer": 1, "mask": 1,
         "friction": 0, "restitution": 0, "mass": 1},
        {"id": 2, "box": [12, 0, 5, 5], "layer": 1, "mask": 1, "mass": 0},
    ],
    "ticks": 10,
    "sample_every": 1,
}
SCENE = {
    "version": 1,
    "nodes": [
        {"id": "chão", "parent": None, "local": {"position": [12, 0]},
         "collider2d": {"box": [0, 0, 5, 5], "layer": 1, "mask": 1},
         "unrelated_metadata": {"file": "not sent"}},
        {"id": "filho", "parent": "chão", "local": {"position": [3, 0]}},
    ],
    "visual": {"unrelated": True},
}


def rejects(code, func, *args, **kwargs):
    try:
        func(*args, **kwargs)
    except RunnerError as e:
        assert e.code == code, e.diagnostic
    else:
        raise AssertionError(f"Expected {code}.")


def main():
    pin = hashlib.sha256(ENGINE.read_bytes()).hexdigest()
    actual = run_engine(ENGINE, pin, "rigid-2d-preview", scene=PROBE)
    assert actual["isolation"]["filesystem"] == "private-ro-bubblewrap"
    with tempfile.TemporaryDirectory(prefix="mossrail-preview-check-") as tmp:
        fixture = Path(tmp) / "input.json"
        fixture.write_bytes(prepare_rigid_preview(PROBE))
        native = subprocess.check_output([str(ENGINE), "rigid-2d", str(fixture)], timeout=10)
        assert actual["result"] == json.loads(native)
        assert any(frame["contacts"] for frame in actual["result"]["samples"])
        assert actual["result"]["samples"][-1]["bodies"][0]["box"][0] == 7
        assert run_engine(ENGINE, pin, "rigid-2d-preview", scene=fixture.read_bytes()) == actual

        staged_graph = prepare_scene(SCENE)
        assert b"metadata" not in staged_graph and b"visual" not in staged_graph
        fixture.write_bytes(staged_graph)
        native = subprocess.check_output([str(ENGINE), "scene-graph", "resolve", str(fixture)], timeout=10)
        graph = run_engine(ENGINE, pin, "scene-graph-resolve", scene=SCENE)["result"]
        assert graph == json.loads(native)
        assert graph["nodes"][0]["collider2d_world"]["box"] == [12, 0, 5, 5]
        assert graph["nodes"][1]["world"][-2:] == [15, 0]

    rejects("MR_BOUND_INPUT", run_engine, ENGINE, pin, "rigid-2d-preview")
    rejects("MR_BOUND_INPUT", run_engine, ENGINE, pin, "version", scene=PROBE)
    rejects("MR_BOUND_INPUT", run_engine, ENGINE, pin, "rigid-2d-preview",
            scene=b'{"ticks":1,"ticks":2}')
    rejects("MR_BOUND_INPUT", prepare_rigid_preview, {**PROBE, "actions": []})
    rejects("MR_BOUND_INPUT", prepare_rigid_preview, {**PROBE, "ticks": 121})
    rejects("MR_BOUND_INPUT", prepare_rigid_preview, {**PROBE, "sample_every": True})
    rejects("MR_BOUND_INPUT", prepare_rigid_preview, {**PROBE, "bodies": PROBE["bodies"] * 33})
    rejects("MR_BOUND_INPUT", prepare_rigid_preview,
            {**PROBE, "bodies": [PROBE["bodies"][0], {**PROBE["bodies"][1], "mass": 1}]})
    rejects("MR_BOUND_INPUT", prepare_rigid_preview,
            {**PROBE, "config": {**PROBE["config"], "gravity": [0, 9]}})
    rejects("MR_BOUND_INPUT", prepare_scene,
            {"version": 1, "nodes": [{"id": "n", "local": {"position": [True, 0]}}]})
    rejects("MR_BOUND_OUTPUT", run_engine, ENGINE, pin, "rigid-2d-preview", scene=PROBE,
            limits=Limits(output_bytes=128))
    rejects("MR_BOUND_PIN", run_engine, ENGINE, "0" * 64, "rigid-2d-preview", scene=PROBE)

    invalid = deepcopy(actual["result"])
    invalid["samples"][-1]["tick"] = 9
    rejects("MR_BOUND_RESULT", native_value, "rigid-2d-preview", json.dumps(invalid).encode(), PROBE)
    invalid = deepcopy(graph)
    invalid["nodes"][0]["id"] = "another node"
    rejects("MR_BOUND_RESULT", native_value, "scene-graph-resolve", json.dumps(invalid).encode(), SCENE)
    print("Bounded rigid probe and scene: native parity/contact, UTF-8/AABB, exact schemas, rejected bounds/pin and malformed results.")


if __name__ == "__main__":
    main()
