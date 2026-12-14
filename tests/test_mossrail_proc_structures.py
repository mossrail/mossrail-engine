"""Determinism and geometry properties for structural generators."""
from collections import deque
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_proc_structures import generate


def connectivity(grid):
    places = {(x, y) for y, row in enumerate(grid) for x, c in enumerate(row) if c == "."}
    found = set()
    if places:
        queue = deque([min(places)])
        while queue:
            x, y = loc = queue.popleft()
            if loc in found:
                continue
            found.add(loc)
            queue.extend(p for p in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)) if p in places)
    return len(places), len(found)


class Structures(unittest.TestCase):
    def shape(self, grid, w, h):
        self.assertEqual(len(grid), h)
        self.assertTrue(all(len(row) == w and set(row) <= {"#", "."} and row[0] == row[-1] == "#"
                            for row in grid))
        self.assertEqual(grid[0], "#" * w)
        self.assertEqual(grid[-1], "#" * w)

    def test_bsp_rooms_and_portal_free_connectivity(self):
        for w, h in ((8, 8), (12, 64), (64, 12), (96, 71)):
            for seed in range(7):
                grid = generate("bsp", w, h, seed, {"depth": 5})
                self.shape(grid, w, h)
                total, seen = connectivity(grid)
                self.assertGreater(total, 8)
                self.assertEqual(total, seen)
        a = generate("bsp", 48, 48, 1, {"depth": 4})
        self.assertEqual(a, generate("bsp", 48, 48, 1, {"depth": 4}))
        self.assertNotEqual(a, generate("bsp", 48, 48, 2, {"depth": 4}))
        self.assertNotEqual(a, generate("bsp", 48, 48, 1, {"depth": 0}))

    def test_cellular_real_smoothing_and_seed_effect(self):
        a = generate("cellular", 33, 29, 512, {"fill_ppm": 440_000, "steps": 4})
        self.shape(a, 33, 29)
        self.assertEqual(a, generate("cellular", 33, 29, 512, {"fill_ppm": 440_000, "steps": 4}))
        self.assertNotEqual(a, generate("cellular", 33, 29, 513, {"fill_ppm": 440_000, "steps": 4}))
        self.assertNotEqual(a, generate("cellular", 33, 29, 512, {"fill_ppm": 440_000, "steps": 0}))
        self.assertEqual(generate("cellular", 8, 8, 0, {"fill_ppm": 1_000_000, "steps": 1}), ["#" * 8] * 8)

    def test_strict_config(self):
        for args in (("bsp", 7, 10, 1, {"depth": 2}), ("bsp", 8, 8, -1, {"depth": 2}),
                     ("bsp", 8, 8, 1, {"depth": True}), ("bsp", 8, 8, 1, {"depth": 9}),
                     ("cellular", 8, 8, 1, {"fill_ppm": 1, "steps": 2, "extra": 0}),
                     ("cellular", 8, 8, 1, {"fill_ppm": 1_000_001, "steps": 2})):
            with self.assertRaises(Fault) as error:
                generate(*args)
            self.assertEqual(error.exception.data["code"], "MR_PROC_SCHEMA")


if __name__ == "__main__":
    unittest.main()
