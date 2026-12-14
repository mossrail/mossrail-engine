"""Prove deterministic BFS, footprint, and directed-portal semantics."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_level_blockout_routes import analyze


def run(rows, spawn, ends, portals=(), clearance=1):
    return analyze({"rows": rows, "width": len(rows[0]), "height": len(rows), "tile_px": 16},
                   {"spawn": spawn, "goals": [{"id": name, "at": end} for name, end in ends],
                    "portals": portals, "actors": [], "volumes": []}, clearance)


class Routes(unittest.TestCase):
    def test_deterministic_tie_and_void_heatmap(self):
        result = run(["...", "..#", "###"], [0, 0], [("easy", [1, 1]), ("wall", [2, 1])])
        self.assertEqual(result["heatmap"], [[0, 1, 2], [1, 2, None], [None, None, None]])
        self.assertEqual(result["visited_cells"], 5)
        goal, wall = result["goals"]
        self.assertEqual((goal["route"], goal["steps"], goal["distance_px"]), ([[0, 0], [1, 0], [1, 1]], 2, 32))
        self.assertFalse(wall["reachable"])
        self.assertIsNone(wall["route"])

    def test_directed_portal_units_distinct_from_pixels(self):
        portal = {"id": "over", "from": [1, 0], "to": [3, 0]}
        rows = ["..#.."]
        result = run(rows, [0, 0], [("right", [4, 0])], [portal])["goals"][0]
        self.assertEqual(result["route"], [[0, 0], [1, 0], [3, 0], [4, 0]])
        self.assertEqual((result["steps"], result["distance_px"]), (3, 32))
        self.assertEqual(result["portal_transitions"], [{**portal, "step": 2}])
        self.assertFalse(run(rows, [4, 0], [("left", [0, 0])], [portal])["goals"][0]["reachable"])

    def test_clearance_invalidates_endpoint_and_narrow_gap(self):
        rows = ["..#...", "......", "..#..."]
        portal = {"id": "fits-only-one", "from": [0, 0], "to": [5, 0]}
        goal = [("far", [4, 0])]
        self.assertTrue(run(rows, [0, 0], goal, [portal])["goals"][0]["reachable"])
        result = run(rows, [0, 0], goal, [portal], 2)
        self.assertFalse(result["goals"][0]["reachable"])
        self.assertEqual(result["visited_cells"], 2)
        with self.assertRaises(Fault) as caught:
            run(rows, [1, 0], goal, clearance=2)
        self.assertEqual(caught.exception.data["code"], "MR_BLOCKOUT_GEOMETRY")


if __name__ == "__main__":
    unittest.main()
