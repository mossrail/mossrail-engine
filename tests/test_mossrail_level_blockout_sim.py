#!/usr/bin/env python3
"""Exercise technical blockout actions and contact geometry without game rules."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
from mossrail_document import Fault
from mossrail_level_blockout_sim import simulate


class BlockoutSim(unittest.TestCase):
    def setUp(self):
        self.grid = {"width": 7, "height": 4, "tile_px": 16,
                     "rows": ["...#...", ".......", ".......", "......."]}
        self.features = {
            "spawn": [0, 0], "goals": [{"id": "end", "at": [6, 3]}],
            "volumes": [{"id": "rest", "kind": "checkpoint", "rect": [1, 0, 1, 1]},
                        {"id": "risk", "kind": "encounter", "rect": [2, 0, 1, 1]},
                        {"id": "hidden", "kind": "secret", "rect": [6, 3, 1, 1]},
                        {"id": "starter", "kind": "safe", "rect": [0, 0, 1, 1]},
                        {"id": "hall", "kind": "trigger", "rect": [2, 1, 2, 1]}],
            "portals": [{"id": "gate", "from": [2, 1], "to": [6, 3]}],
            "actors": [{"id": "coin", "kind": "resource", "at": [1, 0]},
                       {"id": "guard", "kind": "enemy", "at": [2, 0]}],
        }

    def test_playthrough_records_entry_and_exact_checkpoint(self):
        actions = ["portal:gate", "right", "right", "right", "left", "right", "down",
                   "portal:gate", "respawn", "right"]
        before = deepcopy((self.grid, self.features, actions))
        out = simulate(self.grid, self.features, actions)
        self.assertEqual((self.grid, self.features, actions), before)
        self.assertEqual(out["goals_reached"], ["end"])
        self.assertEqual(out["resources_collected"], ["coin"])
        self.assertEqual(out["blocked_attempts"], 2)
        self.assertEqual(out["final_position"], [2, 0])
        self.assertEqual(out["respawn_position"], [1, 0])
        self.assertEqual([(r["step"], r["reason"], r["before"], r["after"])
                          for r in out["trace"] if r["blocked"]],
                         [(1, "portal_origin", [0, 0], [0, 0]), (4, "collision", [2, 0], [2, 0])])
        self.assertEqual([(r["step"], r["kind"], r["id"]) for r in out["events"]],
                         [(0, "safe", "starter"), (2, "checkpoint", "rest"), (2, "resource", "coin"),
                          (3, "encounter", "risk"), (3, "enemy", "guard"), (5, "checkpoint", "rest"),
                          (6, "encounter", "risk"), (6, "enemy", "guard"), (7, "trigger", "hall"),
                          (8, "portal", "gate"), (8, "secret", "hidden"), (8, "goal", "end"),
                          (9, "respawn", "rest"), (9, "checkpoint", "rest"),
                          (10, "encounter", "risk"), (10, "enemy", "guard")])
        self.assertEqual(simulate(self.grid, self.features, actions), out)

    def test_footprint_contact_is_not_position_equality(self):
        features = deepcopy(self.features)
        features["goals"] += [{"id": "near", "at": [1, 0]}]
        features["portals"][0]["from"] = [1, 1]
        out = simulate(self.grid, features, ["right", "right", "down", "portal:gate", "respawn"], 2)
        self.assertEqual(out["goals_reached"], ["near"])
        self.assertEqual(out["resources_collected"], ["coin"])
        self.assertEqual(out["respawn_position"], [0, 0])
        self.assertEqual(out["final_position"], [0, 0])
        self.assertEqual([x["reason"] for x in out["trace"] if x["blocked"]],
                         ["collision", "portal_clearance"])
        zero = [(e["kind"], e["id"]) for e in out["events"] if e["step"] == 0]
        self.assertEqual(zero, [("checkpoint", "rest"), ("safe", "starter"), ("resource", "coin")])

    def test_bounds_and_invalid_inputs(self):
        self.assertEqual(len(simulate(self.grid, self.features, ["left"]*512)["trace"]), 512)
        for grid, features, actions, size, expected in (
            (self.grid, self.features, ["left"]*513, 1, "MR_BLOCKOUT_SCHEMA"),
            (self.grid, self.features, ["portal:absent"], 1, "MR_BLOCKOUT_SCHEMA"),
            (self.grid, self.features, [True], 1, "MR_BLOCKOUT_SCHEMA"),
            (self.grid, self.features, [], True, "MR_BLOCKOUT_SCHEMA"),
            (self.grid, {**self.features, "spawn": [2, 0]}, [], 2, "MR_BLOCKOUT_GEOMETRY"),
            ({**self.grid, "width": 8}, self.features, [], 1, "MR_BLOCKOUT_SCHEMA"),
        ):
            with self.subTest(expected=expected), self.assertRaises(Fault) as exc:
                simulate(grid, features, actions, size)
            self.assertEqual(exc.exception.data["code"], expected)


if __name__ == "__main__":
    unittest.main()
