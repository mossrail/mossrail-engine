#!/usr/bin/env python3
"""Reproduce authored spatial failures and read real native telemetry."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "build/engine"
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_document import Fault
from mossrail_gameplay_spatial import evaluate


def rule(**fields):
    return {"kind":"spatial", "id":"player-space", "entity":"player", "bounds":[0,0,20,30],
            "max_stationary_frames":0, "fall_velocity_threshold":2.5, "max_fall_frames":0, **fields}


def row(frame, pivot=(5,5), velocity=(0,0), aabb=(4,4,2,2), collisions=()):
    target = [] if pivot is None else [{"id":"player", "pivot":list(pivot), "aabb":list(aabb)}]
    if target and velocity is not None:
        target[0]["velocity"] = list(velocity)
    return {"frame":frame, "entities":target, "collisions":list(collisions)}


class Spatial(unittest.TestCase):
    def test_idle_is_valid_unless_an_authored_streak_limit_is_exceeded(self):
        frames = [row(i) for i in range(3)]
        self.assertTrue(evaluate(frames, rule())["passed"])
        self.assertTrue(evaluate(frames, rule(max_stationary_frames=3))["passed"])
        result = evaluate(frames, rule(max_stationary_frames=2))
        self.assertFalse(result["passed"])
        self.assertEqual(result["evidence"]["longest_stationary_frames"], 3)
        self.assertEqual(result["evidence"]["first_failure"], {
            "frame":2, "reason":"stationary_streak", "frames":3,
        })

    def test_fall_is_consecutive_positive_velocity_and_requires_observation(self):
        frames = [row(i, velocity=(0,y)) for i,y in enumerate([3,-3,2.5,2.6,4])]
        result = evaluate(frames, rule(max_fall_frames=2))
        self.assertEqual(result["evidence"]["longest_fall_frames"], 3)
        self.assertEqual(result["evidence"]["first_failure"], {
            "frame":4, "reason":"fall_streak", "frames":3, "velocity_y":4,
        })
        missing = [row(0, velocity=None)]
        self.assertTrue(evaluate(missing, rule())["passed"])
        result = evaluate(missing, rule(max_fall_frames=2))
        self.assertEqual(result["evidence"]["first_failure"]["reason"], "missing_velocity")

    def test_first_witness_and_later_counts_include_actual_bbox_and_collisions(self):
        frames = [row(4, aabb=(18,28,2,2), collisions=("solid",)),
                  row(5, aabb=(19,0,2,2), collisions=("solid",)),
                  row(6, pivot=None), row(7, aabb=(-1,0,2,2))]
        result = evaluate(frames, rule(max_collisions=1))
        self.assertFalse(result["passed"])
        self.assertEqual(result["evidence"]["first_failure"],
                         {"frame":5, "reason":"out_of_bounds", "aabb":[19,0,2,2]})
        self.assertEqual(result["evidence"]["missing_frames"], 1)
        self.assertEqual(result["evidence"]["out_of_bounds_frames"], 2)
        self.assertEqual(result["evidence"]["collisions"], 2)
        collision_only = evaluate(frames[:1], rule(max_collisions=0))
        self.assertEqual(collision_only["evidence"]["first_failure"],
                         {"frame":4, "reason":"collision_budget", "collisions":1})

    def test_missing_evidence_and_malformed_checks_do_not_pass(self):
        no_collision = row(0)
        del no_collision["collisions"]
        self.assertIsNone(evaluate([no_collision], rule())["evidence"]["collisions"])
        for frames, check in (
            ([], rule()), ([row(0),row(2)], rule()), ([no_collision], rule(max_collisions=2)),
            ([row(0)], rule(max_fall_frames=True)), ([row(0)], rule(bounds=[0,0,2,float("inf")])),
            ([row(0)], rule(fall_velocity_threshold=0)), ([row(0)], rule(max_collisions=None)),
        ):
            with self.assertRaises(Fault) as caught:
                evaluate(frames, check)
            self.assertEqual(caught.exception.data["code"], "MR_GAMEPLAY_SCHEMA")

    def test_examines_native_ronda_neon_frame_data(self):
        with tempfile.TemporaryDirectory(prefix="mossrail-spatial-native-") as temp:
            demo = ROOT / "demos/portable/ronda-neon"
            out = Path(temp) / "run"
            subprocess.run([ENGINE, "--project", demo, "--frames", "200", "--input",
                            demo/"input.json", "--out", out, "--scale", "1", "--capture", "1"],
                           check=True, capture_output=True, timeout=25)
            trace = json.loads((out/"telemetry.json").read_bytes())
        good = evaluate(trace["frames"], rule(bounds=[-1,-1,320,181], max_fall_frames=200))
        self.assertTrue(good["passed"], good)
        self.assertEqual(good["evidence"]["frame_count"], 200)
        self.assertEqual(good["evidence"]["missing_velocity_frames"], 0)
        self.assertTrue(trace["frames"][-1]["goal"])
        forced = evaluate(trace["frames"], rule(bounds=[0,0,1,1]))
        self.assertEqual(forced["evidence"]["first_failure"]["reason"], "out_of_bounds")
        self.assertEqual(forced["evidence"]["first_failure"]["frame"], 0)


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        ENGINE = Path(sys.argv.pop(1)).resolve()
    unittest.main()
