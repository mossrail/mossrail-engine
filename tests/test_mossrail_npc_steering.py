"""Steering path, avoidance, sight and local flee proofs."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_npc_steering import advance


class Steering(unittest.TestCase):
    def test_a_star_obstacle_detour_and_stable_tie(self):
        grid = [".....", ".###.", "....."]
        expected = advance(grid, [0, 1], "chase", [4, 1])
        self.assertEqual(expected["next"], [0, 0])
        self.assertEqual(expected["path_remaining"], 5)
        for intent in ("patrol", "search", "form", "forage"):
            self.assertEqual(advance(grid, [0, 1], intent, [4, 1]), expected)
        path = advance(grid, [0, 1], "search", [4, 1], occupied=[[0, 0]])
        self.assertEqual(path["next"], [0, 2])
        self.assertTrue(advance(grid, [0, 1], "chase", [4, 1], occupied=[[4, 1]])["blocked"])
        self.assertTrue(advance(grid, [0, 1], "chase", [4, 1], occupied=[[0, 0], [0, 2]])["blocked"])

    def test_cover_nearest_reachable_outside_line_of_sight(self):
        grid = [".....", "..#..", "....."]
        result = advance(grid, [3, 2], "cover", None, threat=[0, 2])
        self.assertEqual(result["reason"], "cover")
        self.assertEqual(result["next"], [3, 1])
        self.assertEqual(result["target"], [3, 1])
        sheltered = advance(grid, result["target"], "cover", None, threat=[0, 2])
        self.assertEqual(sheltered["reason"], "already_in_cover")
        self.assertTrue(advance(["...."], [1, 0], "cover", None, threat=[0, 0])["blocked"])

    def test_flee_and_rest(self):
        grid = ["...", "...", "..."]
        result = advance(grid, [1, 1], "flee", None, occupied=[[1, 0]], threat=[0, 1])
        self.assertEqual(result["next"], [2, 1])
        corner = advance(grid, [2, 2], "flee", None, threat=[0, 0])
        self.assertEqual(corner["next"], [2, 2])
        self.assertTrue(corner["blocked"])
        self.assertEqual(advance(grid, [1, 1], "rest", [2, 2])["next"], [1, 1])


if __name__ == "__main__":
    unittest.main()
