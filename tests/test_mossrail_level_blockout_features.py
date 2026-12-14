#!/usr/bin/env python3
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_level_blockout_features import validate


GRID = [".#..", ".###", "...."]
FEATURES = {
    "spawn": [0, 0], "goals": [{"id": "exit", "at": [3, 2]}],
    "volumes": [{"id": "intro", "kind": "trigger", "rect": [0, 0, 2, 2]}],
    "portals": [{"id": "door", "from": [2, 0], "to": [1, 2]}],
    "actors": [{"id": "foe", "kind": "enemy", "at": [2, 2]}],
}


class FeaturesTest(unittest.TestCase):
    def reject(self, value, code, grid=GRID):
        with self.assertRaises(Fault) as denied:
            validate(grid, value)
        self.assertEqual(denied.exception.data["code"], code)

    def test_detached_metadata_and_mixed_volume_allowed(self):
        result = validate(GRID, FEATURES)
        self.assertEqual(result, FEATURES)
        result["spawn"][0] = 2
        result["goals"][0]["at"][0] = 0
        result["portals"][0]["to"][1] = 1
        self.assertNotEqual(result, FEATURES)
        self.assertEqual(FEATURES["portals"][0]["to"], [1, 2])

    def test_shape_bool_ids_and_latent_actions_refused(self):
        self.reject({**FEATURES, "spawn": [True, 0]}, "MR_BLOCKOUT_SCHEMA")
        self.reject({**FEATURES, "callbacks": []}, "MR_BLOCKOUT_SCHEMA")
        self.reject({**FEATURES, "actors": [{**FEATURES["actors"][0], "action": "example"}]}, "MR_BLOCKOUT_SCHEMA")
        self.reject({**FEATURES, "goals": [{"id": "door", "at": [0, 0]}]}, "MR_BLOCKOUT_SCHEMA")
        self.reject({**FEATURES, "goals": [{"id": "x" * 65, "at": [0, 0]}]}, "MR_BLOCKOUT_SCHEMA")
        self.reject({**FEATURES, "actors": [{}] * 65}, "MR_BLOCKOUT_SCHEMA")
        self.reject(FEATURES, "MR_BLOCKOUT_SCHEMA", ["..", "."])
        self.reject(FEATURES, "MR_BLOCKOUT_SCHEMA", ["a.", ".."])

    def test_geometry_all_location_types(self):
        self.reject({**FEATURES, "spawn": [4, 0]}, "MR_BLOCKOUT_GEOMETRY")
        for group, field in (("goals", "at"), ("actors", "at"), ("portals", "from"), ("portals", "to")):
            raw = deepcopy(FEATURES)
            raw[group][0][field] = [1, 0]
            self.reject(raw, "MR_BLOCKOUT_GEOMETRY")
        for rect in ([1, 0, 1, 2], [1, 1, 0, 1], [0, 0, 5, 1], [0, -1, 1, 1]):
            raw = deepcopy(FEATURES)
            raw["volumes"][0]["rect"] = rect
            self.reject(raw, "MR_BLOCKOUT_GEOMETRY")

    def test_all_declared_feature_types(self):
        raw = deepcopy(FEATURES)
        raw["volumes"] = [{"id": kind, "kind": kind, "rect": [0, 0, 1, 1]}
                          for kind in ("trigger", "safe", "encounter", "secret", "checkpoint")]
        raw["actors"].append({"id": "ore", "kind": "resource", "at": [0, 0]})
        self.assertEqual(validate(GRID, raw), raw)


if __name__ == "__main__":
    unittest.main()
