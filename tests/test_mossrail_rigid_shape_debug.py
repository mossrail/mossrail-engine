#!/usr/bin/env python3
"""Native contact debug geometry and sparse retained sensor lifecycle reports."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as xml

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else ROOT / "build/engine"
TOOL = ROOT / "tools/mossrail_rigid_shape_debug.py"
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_document import Fault
from mossrail_rigid_shape_debug import summarize


def sensor(tick, kind):
    return {"a": 2, "b": 4, "type": kind, "tick": tick}


def sample(tick, events):
    return {"tick": tick, "bodies": [{"id": 2, "center": [8, 12]}, {"id": 4, "center": [9, 12]}],
            "contacts": [], "sensor_events": events}


class PhysicsDebugTest(unittest.TestCase):
    def test_actual_native_contact_geometry_in_local_json_and_svg(self):
        with tempfile.TemporaryDirectory(prefix="mossrail-rigid-debug-") as folder:
            root = Path(folder)
            scene = root / "native.json"
            scene.write_text(json.dumps({"config": {"gravity": [0, 150]}, "ticks": 12,
                "sample_every": 3, "bodies": [
                    {"id": 1, "shape": {"type": "circle", "radius": 2}, "center": [0, 6]},
                    {"id": 2, "shape": {"type": "box", "half": [20, 2]}, "center": [0, 10], "mass": 0},
                ]}))
            proc = subprocess.run([ENGINE, "rigid-shape-2d", scene], capture_output=True, timeout=10)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            trace = root / "trace.json"
            trace.write_bytes(proc.stdout)
            output, svg = root / "debug.json", root / "debug.svg"
            cmd = [sys.executable, TOOL, trace, "--out", output, "--tick", "12", "--svg", svg]
            first = subprocess.run(cmd, capture_output=True, timeout=10)
            self.assertEqual(first.returncode, 0, first.stderr)
            evidence = json.loads(output.read_bytes())
            native = json.loads(proc.stdout)["samples"][-1]
            self.assertEqual(evidence["selected_sample"]["contacts"], native["contacts"])
            self.assertGreater(evidence["contacts_observed"], 0)
            self.assertGreater(evidence["nonzero_impulse_contacts"], 0)
            self.assertIsNone(evidence["sensor_lifecycles"])
            self.assertIsNone(evidence["selected_sample"]["sensor_events"])
            self.assertEqual(evidence["first_tick"], 3)
            element = xml.fromstring(svg.read_bytes())
            self.assertEqual(len(element.findall("{http://www.w3.org/2000/svg}line")), len(native["contacts"]))
            self.assertEqual(trace.read_bytes(), proc.stdout)
            before = output.read_bytes(), svg.read_bytes()
            repeat = subprocess.run(cmd, capture_output=True, timeout=10)
            self.assertEqual(repeat.returncode, 2, repeat.stderr)
            self.assertFalse(repeat.stdout)
            self.assertEqual((output.read_bytes(), svg.read_bytes()), before)

    def test_actual_native_sensor_events_survive_sparse_output_without_impulse(self):
        fixture = {"config": {"gravity": [0, 0]}, "ticks": 8, "sample_every": 4, "bodies": [
            {"id": 1, "shape": {"type": "circle", "radius": 1}, "center": [0, 0], "velocity": [120, 0]},
            {"id": 2, "shape": {"type": "circle", "radius": 3}, "center": [6, 0], "mass": 0, "sensor": True},
        ]}
        with tempfile.TemporaryDirectory(prefix="mossrail-sensor-debug-") as folder:
            path = Path(folder) / "sensor.json"
            path.write_text(json.dumps(fixture))
            process = subprocess.run([ENGINE, "rigid-shape-2d", path], capture_output=True, timeout=10)
            self.assertEqual(process.returncode, 0, process.stderr)
            traces = json.loads(process.stdout)
        rows = traces["samples"]
        raw = [event for row in rows for event in row["sensor_events"]]
        self.assertEqual([event["type"] for event in raw], ["begin", "end"])
        self.assertTrue(any(event["tick"] != row["tick"] for row in rows for event in row["sensor_events"]))
        report = summarize(traces)
        self.assertEqual(report["sensor_lifecycles"],
                         [{"a": 1, "b": 2, "entered": raw[0]["tick"], "exited": raw[1]["tick"]}])
        self.assertEqual(report["contacts_observed"], 0)
        self.assertEqual(rows[-1]["bodies"][0]["velocity"], [120.0, 0.0])

    def test_sparse_sensor_lifecycles_keep_native_substep_order(self):
        result = summarize({"hz": 60, "samples": [
            sample(5, [sensor(2, "begin"), sensor(2, "end"), sensor(5, "begin")]),
            sample(10, [sensor(8, "end"), sensor(9, "begin")]),
        ]}, tick=5)
        self.assertEqual(result["sensor_lifecycles"], [
            {"a": 2, "b": 4, "entered": 2, "exited": 2},
            {"a": 2, "b": 4, "entered": 5, "exited": 8},
            {"a": 2, "b": 4, "entered": 9, "exited": None},
        ])
        self.assertEqual(result["selected_sample"]["sensor_events"][0]["tick"], 2)
        self.assertIsNone(result["peak_normal_impulse"])

    def test_reject_malformed_or_inconsistent_event_and_normal_reports(self):
        for rows in (
            [sample(5, [sensor(2, "end")])],
            [sample(5, [sensor(2, "begin"), sensor(3, "begin")])],
            [sample(5, [sensor(3, "begin"), sensor(2, "end")])],
            [sample(5, []), sample(8, [sensor(5, "begin")])],
            [sample(5, []), {"tick": 6, "bodies": [], "contacts": []}],
            [{**sample(5, []), "contacts": [{"a": 2, "b": 4, "point": [0, 0],
                                          "normal": [.2, .1], "impulse": 1}]}],
        ):
            with self.assertRaises(Fault) as failure:
                summarize({"hz": 60, "samples": rows})
            self.assertEqual(failure.exception.data["code"], "MR_RIGID_DEBUG")
        with self.assertRaises(Fault):
            summarize({"hz": 60, "samples": [sample(5, [])]}, tick=4)


if __name__ == "__main__":
    unittest.main()
