"""Controller-world integer motion, contacts and ramp floor checks."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_controller_world import boxes, ramp_floor, validate, zone
from mossrail_document import Fault


def geometry():
    return {"solids": [{"id": "lift", "lo": [-8, -2, 3], "hi": [8, 0, 17], "velocity": [4, -3, 2]}],
            "ramps": [{"id": "up", "lo": [0, 0, 0], "hi": [9, 6, 10], "axis": "x", "rise": "positive"},
                      {"id": "down", "lo": [20, -9, 4], "hi": [22, 3, 12], "axis": "z", "rise": "negative"}],
            "zones": [{"id": "lake", "kind": "water", "lo": [0, -7, 1], "hi": [10, 4, 20]}]}


class ControllerWorld(unittest.TestCase):
    def test_absolute_platform_tick_and_detached_result(self):
        world = validate(geometry())
        one = boxes(world, 3)[0]
        self.assertEqual(one["lo"], [4, -11, 9])
        self.assertEqual(one["hi"], [20, -9, 23])
        self.assertEqual(one["velocity"], [4, -3, 2])
        one["velocity"][0] = 100
        self.assertEqual(boxes(world, 1)[0]["lo"], [-4, -5, 5])

    def test_closed_low_open_high_zone_contacts(self):
        world = validate(geometry())
        self.assertEqual(zone(world, [0, -7, 1], "water")["id"], "lake")
        self.assertIsNone(zone(world, [10, -7, 1], "water"))
        self.assertIsNone(zone(world, [0, 4, 1], "water"))
        self.assertIsNone(zone(world, [0, 0, 1], "ladder"))

    def test_signed_integer_slope_and_step_gate(self):
        world = validate(geometry())
        self.assertEqual(ramp_floor(world, [2, 1, 3], 0), (1, "up"))
        self.assertEqual(ramp_floor(world, [8, 4, 3], 1), (5, "up"))
        self.assertEqual(ramp_floor(world, [20, 2, 4], 1), (3, "down"))
        self.assertEqual(ramp_floor(world, [21, -8, 11], 1), (-8, "down"))
        self.assertIsNone(ramp_floor(world, [2, 5, 3], 1))
        self.assertIsNone(ramp_floor(world, [9, 6, 3], 1))
        equal = {**next(row for row in world["ramps"] if row["id"] == "up"), "id": "a"}
        world = validate({**world, "ramps": [*world["ramps"], equal]})
        self.assertEqual(ramp_floor(world, [8, 4, 3], 1), (5, "a"))

    def test_malformed_and_cross_kind_duplicate(self):
        duplicate = geometry()
        duplicate["zones"][0]["id"] = "lift"
        invalid_velocity = geometry()
        invalid_velocity["solids"][0]["velocity"] = [0, 1001, 0]
        invalid_position = geometry()
        invalid_position["ramps"][0]["hi"] = [1_000_001, 6, 10]
        invalid_height = deepcopy(geometry())
        invalid_height["zones"][0]["hi"] = [10, -7, 20]
        for bad in (duplicate, invalid_velocity, invalid_position, invalid_height):
            with self.assertRaises(Fault) as caught:
                validate(bad)
            self.assertEqual(caught.exception.data["code"], "MR_CONTROLLER_WORLD")


if __name__ == "__main__":
    unittest.main()
