#!/usr/bin/env python3
"""Exercise committed technical courses via the public controller CLI."""
import json
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


class TechnicalCourses(unittest.TestCase):
    def solve(self, path):
        fixture = ROOT / "fixtures/controller" / path
        original = fixture.read_bytes()
        args = [ROOT / "mossrail", "controller", "run", "--course", fixture.relative_to(ROOT)]
        output = subprocess.run(args, cwd=ROOT, capture_output=True, timeout=15)
        self.assertEqual(output.returncode, 0, output.stderr.decode())
        self.assertEqual(output.stderr, b"")
        self.assertEqual(fixture.read_bytes(), original)
        report = json.loads(output.stdout)
        self.assertEqual(report["schema"], "mossrail.controller-report/v1")
        self.assertEqual(len(report["frames"]), sum(row["repeat"] for row in json.loads(original)["inputs"]))
        return report

    def test_side_ramp_ladder_and_wall(self):
        report = self.solve("side-course.json")
        self.assertEqual(report, self.solve("side-course.json"))
        frames = report["frames"]
        self.assertEqual(report["mode"], "side")
        self.assertTrue(all(tick["pos"][2] == 0 for tick in frames))
        ramp = [tick for tick in frames if tick["contacts"].get("y", {}).get("id") == "approach-ramp"]
        self.assertGreater(len(ramp), 1)
        self.assertGreater(ramp[-1]["pos"][1], ramp[0]["pos"][1])
        climbs = [tick for tick in frames if tick["action"] == "climb"]
        self.assertGreater(len(climbs), 1)
        self.assertGreater(climbs[-1]["pos"][1], climbs[0]["pos"][1])
        last = frames[-1]
        self.assertEqual(last["contacts"]["x"]["id"], "end-wall")
        self.assertEqual(last["pos"][0], 504)

    def test_idle_character_rides_actual_platform(self):
        report = self.solve("side-platform.json")
        self.assertEqual(report["mode"], "side")
        frames = report["frames"]
        self.assertTrue(all(tick["grounded"] and tick["contacts"]["y"]["id"] == "moving-pallet"
                            for tick in frames))
        self.assertEqual([tick["pos"] for tick in frames], [[2 * i, 0, 0] for i in range(1, 13)])

    def test_third_person_water_and_real_travel_in_both_horizontal_axes(self):
        report = self.solve("third-person-course.json")
        self.assertEqual(report["mode"], "third_person")
        frames = report["frames"]
        self.assertTrue(any(tick["action"] == "swim" for tick in frames))
        self.assertGreater(frames[2]["pos"][0], 0)
        self.assertGreater(frames[-1]["pos"][2], 0)
        self.assertLess(frames[-1]["pos"][0], frames[2]["pos"][0])
        self.assertNotEqual(frames[0]["camera"], frames[-1]["camera"])


if __name__ == "__main__":
    unittest.main()
