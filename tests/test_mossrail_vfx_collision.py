"""Exact swept particle contact with thin surfaces and deterministic ties."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_vfx_collision import advance


def box(id, lo, hi):
    return {"id": id, "lo": lo, "hi": hi}


class ParticleCollision(unittest.TestCase):
    def test_fast_particle_cannot_tunnel_and_first_wall_wins(self):
        thin = box("near", [30, -5, -5], [31, 5, 5])
        distant = box("far", [91, -5, -5], [95, 5, 5])
        position, velocity, contacts = advance([0, 0, 0], [120, 0, 0], 2, [distant, thin], 500_000)
        self.assertEqual(position, [28, 0, 0])
        self.assertEqual(velocity, [-60, 0, 0])
        self.assertEqual(contacts, [{"id": "near", "axis": 0, "normal": [-1, 0, 0],
                                     "time": [7, 30], "kind": "impact"}])

    def test_diagonal_ground_and_no_false_near_or_tangent_hit(self):
        ground = box("floor", [-30, -2, -30], [30, 0, 30])
        position, velocity, [hit] = advance([-3, 11, 4], [11, -20, -7], 1, [ground], 299_000)
        self.assertEqual(position, [2, 1, 1])
        self.assertEqual(velocity, [11, 5, -7])
        self.assertEqual((hit["normal"], hit["time"]), ([0, 1, 0], [1, 2]))
        self.assertEqual(advance([-3, 1, 4], [3, 0, 5], 1, [ground], 500_000),
                         ([0, 1, 9], [3, 0, 5], []))
        self.assertEqual(advance([-3, 2, 4], [3, 0, 5], 1, [ground], 500_000)[2], [])
        self.assertEqual(advance([0, 1, 0], [0, 5, 0], 1, [ground], 500_000)[2], [])

    def test_corner_tie_start_entry_and_inside_diagnostic(self):
        first = box("a", [5, 5, -3], [8, 8, 3])
        second = {**first, "id": "z"}
        position, vel, [hit] = advance([0, 0, 0], [10, 10, 0], 0, [second, first], 1_000_000)
        self.assertEqual((position, vel, hit["id"], hit["axis"]), ([5, 5, 0], [-10, 10, 0], "a", 0))
        self.assertEqual(advance([5, 5, 0], [1, 1, 0], 0, [first], 0)[2][0]["time"], [0, 1])
        position, velocity, [contact] = advance([6, 6, 0], [10, 0, 0], 0, [first], 1_000_000)
        self.assertEqual((position, velocity, contact["kind"]), ([6, 6, 0], [0, 0, 0], "initial_overlap"))

    def test_bad_geometry(self):
        with self.assertRaises(Fault):
            advance([0, 0, 0], [1, 0, 0], -1, [], 0)
        with self.assertRaises(Fault):
            advance([0, 0, 0], [1, 0, 0], 0, [box("nope", [1, 0, 0], [0, 1, 1])], 0)


if __name__ == "__main__":
    unittest.main()
