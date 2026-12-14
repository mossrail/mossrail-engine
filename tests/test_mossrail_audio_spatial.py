"""Spatial panning, signed Doppler and separate obstruction proofs."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_audio_spatial import spatial
from mossrail_document import Fault

LISTENER = {"position": [0, 0, 0], "velocity": [0, 0, 0], "yaw": 0}
BOX = {"min": [4, -1, -1], "max": [5, 1, 1]}


class Spatial(unittest.TestCase):
    def test_stationary_authored_pan_and_spatial_yaw(self):
        flat = spatial(LISTENER, {"pan": -.75}, [{**BOX, "kind": "occlusion"}])
        self.assertEqual(flat, {"gain": 1., "pan": -.75, "doppler": 1.,
                                "lowpass_hz": 24000, "occluded": False, "obstructed": False})
        at = {"position": [12, 0, 0], "pan": -.9}
        right = spatial(LISTENER, at, [])
        self.assertEqual(right["pan"], 1.)
        self.assertEqual(right["gain"], .5)
        facing = spatial({**LISTENER, "yaw": 90}, at, [])
        self.assertAlmostEqual(facing["pan"], 0.)
        self.assertAlmostEqual(spatial(LISTENER, {"position": [24, 0, 0]}, [])["gain"], .2)
        self.assertEqual(spatial(LISTENER, {"position": [0, 6, 0]}, [])["pan"], 0.)

    def test_doppler_direction_and_velocity_bound(self):
        approaching = spatial(LISTENER, {"position": [0, 0, 6], "velocity": [0, 0, -30]}, [])
        departing = spatial(LISTENER, {"position": [0, 0, 6], "velocity": [0, 0, 30]}, [])
        self.assertAlmostEqual(approaching["doppler"], 343 / 313)
        self.assertAlmostEqual(departing["doppler"], 343 / 373)
        moving_listener = spatial({**LISTENER, "velocity": [0, 0, 100000]},
                                  {"position": [0, 0, 6], "velocity": [0, 0, -100000]}, [])
        self.assertAlmostEqual(moving_listener["doppler"], 443 / 243)
        self.assertEqual(spatial(LISTENER, {"position": [0, 0, 0]}, [])["doppler"], 1.)

    def test_ray_boxes_and_separate_filter_weights(self):
        source = {"position": [12, 0, 0]}
        obstacle, occluder = {**BOX, "kind": "obstruction"}, {**BOX, "kind": "occlusion"}
        light = spatial(LISTENER, source, [obstacle])
        dark = spatial(LISTENER, source, [occluder])
        both = spatial(LISTENER, source, [occluder, obstacle, obstacle])
        self.assertEqual((light["occluded"], light["obstructed"], light["lowpass_hz"]), (False, True, 4200))
        self.assertEqual((dark["occluded"], dark["obstructed"], dark["lowpass_hz"]), (True, False, 1200))
        self.assertAlmostEqual(light["gain"], .5 * .72)
        self.assertAlmostEqual(dark["gain"], .5 * .35)
        self.assertAlmostEqual(both["gain"], .5 * .35 * .72)
        self.assertEqual((both["occluded"], both["obstructed"]), (True, True))
        self.assertFalse(spatial(LISTENER, {"position": [3, 0, 0]}, [obstacle])["obstructed"])
        self.assertFalse(spatial(LISTENER, {"position": [12, 12, 0]}, [obstacle])["obstructed"])

    def test_invalid_values(self):
        for listener, source, boxes in ((LISTENER, {"position": [float("nan"), 0, 2]}, []),
                                        (LISTENER, {"pan": 2}, []),
                                        ({**LISTENER, "yaw": float("inf")}, {}, []),
                                        (LISTENER, {}, [{**BOX, "kind": "unknown"}])):
            with self.assertRaises(Fault) as error:
                spatial(listener, source, boxes)
            self.assertEqual(error.exception.data["code"], "MR_AUDIO_SPATIAL")


if __name__ == "__main__":
    unittest.main()
