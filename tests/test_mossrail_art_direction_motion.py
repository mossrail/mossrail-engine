#!/usr/bin/env python3
"""Preview transform and authored-sprite emitters, with no novel image assets."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_art_direction_motion import PARTICLE_PREFIX, apply
from mossrail_document import Fault


SCENE = {"version": 1, "nodes": [{"id": "Spark", "local": {"position": [1, 2], "scale": [-2, 3]}},
                               {"id": "Other"}],
         "visual": {"camera": {"x": 2, "y": 2, "width": 8, "height": 8},
                    "sprites": {"Spark": {"data": "existing fixture reference", "frames": 2}},
                    "motion": {"duration": 1, "tracks": {"Spark": [
                        {"t": 0, "local": {"rotation_degrees": 10}},
                        {"t": 1, "local": {"scale": [3, 4], "position": [5, 6]}}
                    ]}}}}
PRESET = {"camera": {"x": -2, "y": 4, "width": 64, "height": 32}, "time_ms": 250,
          "node_scales": {"Spark": [2, .5]}, "particles": {"mode": "authored-sprite", "node": "Spark"}}
EMITTER = {"count": 3, "spread_px": 32, "rise_px": 16, "life_ms": 1000, "scale_pct": 50}


class MotionTest(unittest.TestCase):
    def test_camera_and_scaled_default_and_explicit_keyframes(self):
        scene = deepcopy(SCENE)
        report = apply(scene, PRESET)
        self.assertEqual(scene["visual"]["camera"], PRESET["camera"])
        self.assertEqual(report["time_ms"], 250)
        self.assertEqual(report["node_scales"]["Spark"]["motion_keys_scaled"], 2)
        self.assertEqual(scene["nodes"][0]["local"], {"position": [1, 2], "scale": [-4, 1.5]})
        self.assertEqual(scene["visual"]["motion"]["tracks"]["Spark"], [
            {"t": 0, "local": {"rotation_degrees": 10, "scale": [2, .5]}},
            {"t": 1, "local": {"scale": [6, 2], "position": [5, 6]}}])
        self.assertEqual(scene["nodes"][1], {"id": "Other"})
        self.assertTrue(report["particles"]["visible"])

    def test_toggle_only_the_selected_layer(self):
        first, second = deepcopy(SCENE), deepcopy(SCENE)
        report = apply(first, {**PRESET, "particles": {"mode": "off", "node": "Spark"}})
        self.assertFalse(report["particles"]["visible"])
        self.assertNotIn("Spark", first["visual"]["sprites"])
        self.assertIn("Spark", first["visual"]["motion"]["tracks"])
        self.assertEqual(first["nodes"][0]["id"], "Spark")
        apply(second, {**PRESET, "particles": {"mode": "off"}})
        self.assertIn("Spark", second["visual"]["sprites"])

    def test_emitter_reuses_asset_under_source_transform_and_cycles(self):
        def frame(time):
            scene = deepcopy(SCENE)
            report = apply(scene, {**PRESET, "time_ms": time,
                                   "particles": {**PRESET["particles"], "emitter": EMITTER}})
            return scene, report

        scene, report = frame(250)
        self.assertEqual(report["particles"]["instance_count"], 3)
        self.assertEqual(report["particles"]["flavor"], "authored-sprite-instances")
        ids = [PARTICLE_PREFIX + f"{index:02}" for index in (1, 2, 3)]
        self.assertEqual(report["particles"]["instance_ids"], ids)
        self.assertEqual(set(scene["visual"]["sprites"]), {"Spark", *ids})
        for node in scene["nodes"][-3:]:
            self.assertEqual(node["parent"], "Spark")
            self.assertEqual(node["local"]["scale"], [.5, .5])
            self.assertEqual(scene["visual"]["sprites"][node["id"]], SCENE["visual"]["sprites"]["Spark"])
        self.assertEqual(scene["nodes"][-3]["local"]["position"], [-8, -4])
        self.assertEqual(frame(250), (scene, report))
        self.assertEqual(frame(1250)[0], scene)
        self.assertNotEqual(frame(500)[0], scene)

    def test_bad_preset_leaves_stage_unchanged(self):
        tests = [
            ({**PRESET, "camera": {**PRESET["camera"], "width": 2049}}, "MR_ART_DIRECTION_SCHEMA"),
            ({**PRESET, "time_ms": True}, "MR_ART_DIRECTION_SCHEMA"),
            ({**PRESET, "node_scales": {"Other": [0, 1]}}, "MR_ART_DIRECTION_SCHEMA"),
            ({**PRESET, "node_scales": {"missing": [1, 1]}}, "MR_ART_DIRECTION_REFERENCE"),
            ({**PRESET, "particles": {"mode": "authored-sprite", "node": "Other"}}, "MR_ART_DIRECTION_REFERENCE"),
            ({**PRESET, "particles": {**PRESET["particles"], "emitter": {**EMITTER, "count": 17}}},
             "MR_ART_DIRECTION_SCHEMA"),
        ]
        for preset, code in tests:
            scene = deepcopy(SCENE)
            with self.assertRaises(Fault) as refused:
                apply(scene, preset)
            self.assertEqual(refused.exception.data["code"], code)
            self.assertEqual(scene, SCENE)
        scene = deepcopy(SCENE)
        scene["nodes"].append({"id": PARTICLE_PREFIX + "09"})
        with self.assertRaises(Fault) as refused:
            apply(scene, {**PRESET, "particles": {**PRESET["particles"], "emitter": EMITTER}})
        self.assertEqual(refused.exception.data["code"], "MR_ART_DIRECTION_REFERENCE")


if __name__ == "__main__":
    unittest.main()
