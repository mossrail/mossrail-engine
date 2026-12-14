#!/usr/bin/env python3
"""Exercise interpolated camera staging with a real native visual render."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "build/engine"
CLAREIRA = ROOT / "demos/scene-visual/clareira.json"
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_cinematic_camera import stage
from mossrail_document import Fault


def shot(**extra):
    return {"source_ms":400,"duration_ms":1000,"rail":[
        {"at_ms":0,"x":220,"y":130},
        {"at_ms":400,"x":260,"y":145},
        {"at_ms":800,"x":310,"y":125},
    ], **extra}


class CinematicCamera(unittest.TestCase):
    def test_rail_interpolates_and_native_camera_movement_changes_pixels_at_same_source_tick(self):
        original = CLAREIRA.read_bytes()
        scene = json.loads(original)
        staged = stage(scene, shot(), 100)
        self.assertEqual(staged["source_ms"], 500)
        self.assertEqual((staged["camera"]["x"],staged["camera"]["y"]), (226.953125,133.515625))
        self.assertNotEqual(staged["camera"]["x"], 230, "cubic is not linear interpolation")
        self.assertEqual((stage(scene,shot(),400)["camera"]["x"],stage(scene,shot(),1000)["camera"]["x"]),
                         (260,310))
        self.assertEqual(staged["scene"]["visual"]["motion"], scene["visual"]["motion"])
        with tempfile.TemporaryDirectory(prefix="mossrail-cinema-camera-") as tmp:
            root = Path(tmp)
            path = root/"staged.json"
            path.write_text(json.dumps(staged["scene"],ensure_ascii=False),encoding="utf-8")
            results = []
            for label, source in (("original", CLAREIRA), ("staged", path)):
                out = root/label
                subprocess.run([ENGINE,"scene-visual","render",source,"--out",out,"--time-ms","500"],
                               check=True,capture_output=True,timeout=20)
                results.append((json.loads((out/"render.json").read_bytes()),(out/"frame.png").read_bytes()))
            (before, a), (after, b) = results
            self.assertEqual(before["sample_seconds"], after["sample_seconds"])
            self.assertEqual((before["width"],before["height"]), (after["width"],after["height"]))
            self.assertEqual(after["origin"], [staged["camera"]["x"]-after["width"]/2,
                                               staged["camera"]["y"]-after["height"]/2])
            self.assertNotEqual(before["origin"], after["origin"])
            self.assertNotEqual(a,b)
        self.assertEqual(CLAREIRA.read_bytes(), original)

    def test_mouth_changes_only_selected_node_and_existing_track_for_given_cue(self):
        scene = {"version":1,"nodes":[{"id":"cara","local":{"scale":[2,2]}},
                                     {"id":"boca","parent":"cara","local":{"scale":[2,3],"position":[0,1]}}],
                 "visual":{"camera":{"x":0,"y":0,"width":16,"height":16},"motion":{"duration":1,"tracks":{
                     "boca":[{"t":0,"local":{"position":[2,1]}},{"t":1,"local":{"scale":[1,0.5]}}],
                     "cara":[{"t":0,"local":{"scale":[3,4]}}],
                 }}}}
        before = deepcopy(scene)
        settings = shot(lip_node="boca")
        result = stage(scene,settings,500,cue=500)
        derived = result["scene"]
        self.assertTrue(result["lip_applied"])
        self.assertEqual(derived["nodes"][0],scene["nodes"][0])
        self.assertEqual(derived["nodes"][1]["local"], {"scale":[2,4.5],"position":[0,1]})
        motion = derived["visual"]["motion"]["tracks"]
        self.assertEqual(motion["boca"], [{"t":0,"local":{"position":[2,1],"scale":[1,1.5]}},
                                        {"t":1,"local":{"scale":[1,0.75]}}])
        self.assertEqual(motion["cara"],before["visual"]["motion"]["tracks"]["cara"])
        silence = stage(scene,settings,500,cue=0)
        self.assertFalse(silence["lip_applied"])
        self.assertEqual(silence["scene"]["nodes"],before["nodes"])
        self.assertEqual(scene,before)

    def test_bad_camera_rail_time_and_mouth_identity_are_rejected(self):
        scene = json.loads(CLAREIRA.read_bytes())
        before = deepcopy(scene)
        for config, time, cue in (
            (shot(lip_node="missing"),0,10), (shot(),1001,None), (shot(),0,True),
            (shot(rail=[{"at_ms":1,"x":0,"y":0},{"at_ms":2,"x":0,"y":0}]),2,None),
            (shot(rail=[{"at_ms":0,"x":0,"y":0},{"at_ms":2,"x":float("inf"),"y":0}]),2,None),
        ):
            with self.assertRaises(Fault) as failure:
                stage(scene,config,time,cue=cue)
            self.assertEqual(failure.exception.data["code"], "MR_CINEMA_SCHEMA")
            self.assertEqual(scene,before)


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        ENGINE = Path(sys.argv.pop(1)).resolve()
    unittest.main()
