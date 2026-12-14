"""Independent native AABB sweep/ray comparison and moving-platform transport."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "build/engine"


class PhysicsCore(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def caller(self, *args):
        result = subprocess.run([str(ENGINE), *map(str, args)], text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def put(self, name, value):
        path = self.root / name
        path.write_text(json.dumps(value))
        return path

    def test_same_wafer_ray_and_true_continuous_box_contact(self):
        wall = [30, -10, .2, 40]
        ray = self.put("ray.json", {"colliders": [{"id": 2, "box": wall}],
                                   "queries": [{"type": "raycast", "from": [0, 2], "to": [200, 2]}]})
        [hit] = json.loads(self.caller("physics-query", ray))["results"]
        self.assertEqual(hit["id"], 2)
        self.assertEqual(hit["point"], [30, 2])
        self.assertAlmostEqual(hit["fraction"], .15)
        self.assertEqual(hit["normal"], [-1, 0])
        bodies = [{"id": 1, "box": [0, 0, 5, 4], "velocity": [12000, 0]},
                  {"id": 2, "box": wall, "mass": 0}]
        world = {"bodies": bodies, "config": {"gravity": [0, 0], "hz": 60, "substeps": 1},
                 "ticks": 1, "sample_every": 1}
        [sample] = json.loads(self.caller("rigid-2d", self.put("sweep.json", world)))["samples"]
        self.assertAlmostEqual(sample["bodies"][0]["box"][0], 25)
        self.assertEqual(sample["bodies"][0]["velocity"], [0, 0])
        self.assertEqual(sample["contacts"][0]["normal"], [1, 0])
        self.assertAlmostEqual(sample["contacts"][0]["normal_impulse"], 12000)
        self.assertFalse(sample["saturated"])
        [unobstructed] = json.loads(self.caller("rigid-2d", self.put("control.json", {
            **world, "bodies": bodies[:1]})))["samples"]
        self.assertEqual(unobstructed["bodies"][0]["box"][0], 200)
        self.assertFalse(unobstructed["contacts"])

    def test_actual_native_moving_platform_transports_player(self):
        project = self.root / "project"
        self.caller("--new", project, "--template", "platformer")
        path = project / "project.json"
        profile = json.loads(path.read_text())
        profile["map"] = ["0" * 24] * 12 + ["2" * 24] * 4
        profile["player"]["at"] = [35, 110]
        profile["platforms"] = [{"id": "lift", "box": [20, 145, 80, 4],
                                 "travel": [30, 0], "period": 120, "color": 1}]
        profile["goal"] = [250, 120]
        profile["actors"] = []
        path.write_text(json.dumps(profile))
        empty_input = self.put("idle.json", {"events": []})
        out = self.root / "run"
        self.caller("--project", path, "--headless", 1, "--frames", 65, "--input", empty_input, "--out", out)
        frames = json.loads((out / "telemetry.json").read_text())["frames"]
        self.assertEqual(len(frames), 65)
        by_id = lambda frame, name: next(x for x in frame["entities"] if x["id"] == name)
        ridden = [frame for frame in frames if by_id(frame, "player")["grounded"]]
        self.assertGreater(len(ridden), 30)
        offsets = []
        for frame in ridden:
            player = by_id(frame, "player")["aabb"]
            lift = by_id(frame, "lift")["aabb"]
            self.assertAlmostEqual(player[1] + player[3], lift[1], places=5)
            offsets.append(player[0] - lift[0])
        self.assertAlmostEqual(min(offsets), max(offsets), places=5)
        self.assertGreater(by_id(ridden[-1], "player")["aabb"][0] - by_id(ridden[0], "player")["aabb"][0], 10)


if __name__ == "__main__":
    if len(sys.argv) == 2 and not sys.argv[1].startswith("-"):
        ENGINE = Path(sys.argv.pop()).resolve()
    unittest.main()
