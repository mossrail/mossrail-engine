#!/usr/bin/env python3
"""Local ecology constraints, seed replay and real bounded L-system rewriting."""
from hashlib import sha256
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_proc_ecology import generate, rewrite


ROWS = ["....#..", ".#..#..", "....###", "......."]
OPTIONS = {"vegetation_count": 5, "encounter_count": 3, "loot_count": 2, "quest_count": 4,
           "grammar": {"axiom": "F", "rules": {"F": "F[+F]A", "A": "F"}, "iterations": 2}}


class EcologyTest(unittest.TestCase):
    def test_actual_parallel_rewrite_and_explicit_digest(self):
        expected = "F[+F]A[+F[+F]A]F"
        result = rewrite(OPTIONS["grammar"])
        self.assertEqual(result["result"], expected)
        self.assertEqual(result["sha256"], sha256(expected.encode("ascii")).hexdigest())
        unchanged = rewrite({**OPTIONS["grammar"], "iterations": 0})
        self.assertEqual(unchanged["result"], "F")

    def test_unique_points_in_largest_region_and_acyclic_quest_edges(self):
        a = generate(ROWS, 36, OPTIONS)
        self.assertEqual(a, generate(ROWS, 36, OPTIONS))
        self.assertNotEqual(a, generate(ROWS, 37, OPTIONS))
        all_points = [tuple(item["at"]) for item in a["sites"] + a["vegetation"]["placements"]]
        self.assertEqual(len(set(all_points)), 10)
        self.assertEqual(a["graph"]["walkable_region_cells"], 18)
        self.assertTrue(all(ROWS[y][x] == "." and not (x > 4 and y < 2) for x, y in all_points))
        self.assertTrue(a["graph"]["acyclic"])
        self.assertEqual(len(a["graph"]["edges"]), 4)
        self.assertEqual(len({(edge["from"], edge["to"]) for edge in a["graph"]["edges"]}), 4)
        for quest, edge in zip(a["quests"], a["graph"]["edges"]):
            self.assertEqual({key: quest[key] for key in ("from", "to")}, edge)
            self.assertTrue(edge["from"].startswith("encounter-"))
            self.assertTrue(edge["to"].startswith("loot-"))

    def test_impossible_geometry_pairs_and_rewrite_limits(self):
        for rows, options in ((["..#.."], OPTIONS),
                              (ROWS, {**OPTIONS, "quest_count": 7}),
                              (ROWS, {**OPTIONS, "grammar": {"axiom": "F", "rules": {"F": "F" * 64},
                                                            "iterations": 3}}),
                              (ROWS, {**OPTIONS, "grammar": {"axiom": "F", "rules": {"F": "F]"},
                                                            "iterations": 1}})):
            with self.assertRaises(Fault) as denied:
                generate(rows, 0, options)
            self.assertEqual(denied.exception.data["code"], "MR_PROC_UNSAT")

    def test_exact_shapes_caps_and_equal_region_tiebreak(self):
        for seed, patch in ((True, {}), (-1, {}), (0, {"extra": 1}), (0, {"encounter_count": 33}),
                            (0, {"loot_count": False}), (0, {"grammar": {"axiom": "f", "rules": {},
                                                                        "iterations": 0}})):
            with self.assertRaises(Fault) as denied:
                generate(ROWS, seed, {**OPTIONS, **patch})
            self.assertEqual(denied.exception.data["code"], "MR_PROC_SCHEMA")
        tiny = {**OPTIONS, "vegetation_count": 2, "encounter_count": 0, "loot_count": 0, "quest_count": 0}
        placements = generate(["..#.."], 1, tiny)["vegetation"]["placements"]
        self.assertEqual({tuple(item["at"]) for item in placements}, {(0, 0), (1, 0)})


if __name__ == "__main__":
    unittest.main()
