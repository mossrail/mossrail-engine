#!/usr/bin/env python3
"""Verify one exact rebased snapshot through both actual native adapters."""
import base64
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT/"build/engine"
sys.path.insert(0,str(ROOT/"tools"))
from mossrail_anchored_math import compose
from mossrail_anchored_projection import project
from mossrail_document import Fault


def node(identifier,kind,at,parent=None):
    return {"id":identifier,"kind":kind,"at":at,"parent":parent,
            "persistent":False,"layer":"technical","groups":["test"]}


def documents():
    return [
        {"instance":"A","origin":["1000000000000000.000001",0,0],"fragment":{
            "version":1,"nodes":[node("Root","3d",[1,0,3]),node("Hud","2d",[.25,9,.5],"Root")],
            "boxes":[{"id":"Floor","min":[-6,-.5,-6],"max":[6,0,6]},
                     {"id":"Post","min":[2,0,2],"max":[3,2,3]}],
            "volumes":[{"id":"Gate","min":[1,0,3],"max":[2,2,4]}],
        }},
        {"instance":"B","origin":["1000000000000000.5",0,0],"fragment":{
            "version":1,"nodes":[node("Child","2d",[.125,0,-.25],"A.Hud"),
                                 node("Island","2d",[0,0,1])],"boxes":[],"volumes":[],
        }},
    ]


class AnchoredProjection(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory(prefix="mossrail-anchor-native-")))

    def native(self,name,manifest,*argv,input=None):
        file=self.root/name
        file.write_text(json.dumps(manifest),encoding="utf-8")
        args=[str(file) if token=="@MANIFEST" else token for token in argv]
        result=subprocess.run([ENGINE,*args],input=input,text=True,capture_output=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertFalse(result.stderr)
        return [json.loads(line) for line in result.stdout.splitlines()]

    def test_exact_rebase_and_cross_kind_projection_with_real_native_scene_and_raster(self):
        snapshot=compose(documents(),["1000000000000000",0,0])
        frozen=deepcopy(snapshot)
        staging=project(snapshot)
        graph,world=staging["scene2d"],staging["space3d"]
        resolved=self.native("scene.json",graph,"scene-graph","resolve","@MANIFEST")[0]["nodes"]
        by={r["id"]:r for r in resolved}
        self.assertEqual(set(by),{"A.Hud","B.Child","B.Island"})
        self.assertIsNone(by["A.Hud"]["parent"])
        self.assertEqual(snapshot["nodes"]["A.Hud"]["parent"],"A.Root")
        self.assertEqual(by["B.Child"]["parent"],"A.Hud")
        self.assertAlmostEqual(by["A.Hud"]["world"][4],1.250001,places=9)
        self.assertAlmostEqual(by["B.Child"]["world"][4],1.375001,places=9)
        self.assertAlmostEqual(by["B.Child"]["world"][5],3.25)
        self.assertEqual(by["B.Island"]["world"][4:],[.5,1])
        self.assertEqual(next(n for n in graph["nodes"] if n["id"]=="B.Child")["local"]["position"],[.125,-.25])

        self.assertEqual(world["player"]["at"],[0,2,0])
        known=json.loads((ROOT/"fixtures/workshop/scene-space-terrace.json").read_bytes())
        self.assertEqual(world["palette"],known["palette"])
        self.assertEqual([row["id"] for row in world["boxes"]],["A.Floor","A.Post"])
        self.assertAlmostEqual(world["boxes"][1]["min"][0],2.000001,places=9)
        header,frame,done=self.native("world.json",world,"workshop","session3d","--in","@MANIFEST",
                                     input='{"action":"idle"}\n{"end":true}\n')
        self.assertEqual((header["dimension"],header["size"]),(3,[320,180]))
        self.assertEqual(frame["state"]["tick"],0)
        self.assertEqual(done["tick"],1)
        raster=base64.b64decode(frame["indexed_frame"],validate=True)
        self.assertEqual(len(raster),320*180)
        self.assertGreaterEqual(len(set(raster)),3)
        self.assertEqual(snapshot,frozen)

    def test_spawn_uses_clear_fallback_and_empty_selection_uses_only_technical_floor(self):
        safe=project({"nodes":{},"boxes":[],"volumes":[]})["space3d"]
        self.assertEqual([row["id"] for row in safe["boxes"]],["$projection-floor"])
        blocked={"nodes":{},"volumes":[],"boxes":[{"id":"A.Block","min":[-1,0,-1],"max":[1,3,1]}]}
        safe=project(blocked)["space3d"]
        self.assertEqual(safe["player"]["at"],[0,3,0])
        _,frame,_=self.native("blocked.json",safe,"workshop","session3d","--in","@MANIFEST",
                              input='{"action":"idle"}\n{"end":true}\n')
        self.assertTrue(frame["state"]["grounded"])

    def test_malformed_references_spatial_scale_and_shapes_fail_without_mutation(self):
        original=compose(documents(),["1000000000000000",0,0])
        for edit in (
            lambda d:d["boxes"][0].update(max=[150,1,4]),
            lambda d:d["volumes"][0].update(max=d["volumes"][0]["min"]),
            lambda d:d["nodes"]["A.Hud"].update(parent="A.Unknown"),
            lambda d:d["nodes"]["A.Root"].update(parent="B.Child"),
            lambda d:d["nodes"]["B.Child"].update(local=[1,0,1]),
        ):
            state=deepcopy(original)
            edit(state)
            frozen=deepcopy(state)
            with self.assertRaises(Fault) as caught:
                project(state)
            self.assertEqual(caught.exception.data["code"],"MR_ANCHORED_PROJECTION")
            self.assertEqual(state,frozen)


if __name__=="__main__":
    if len(sys.argv)>1 and not sys.argv[1].startswith("-"):
        ENGINE=Path(sys.argv.pop(1)).resolve()
    unittest.main()
