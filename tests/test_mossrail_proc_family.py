#!/usr/bin/env python3
"""Every generator exercises the same production CLI and constrained region contract."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
TEMPLATE=json.loads((ROOT/"fixtures/procedural/lab.json").read_bytes())


class ProceduralFamily(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.spec={**TEMPLATE,"width":16,"height":16,"maximum_walkable":256,"minimum_walkable":0,
                   "ecology":{**TEMPLATE["ecology"],"vegetation_count":0,"encounter_count":0,"loot_count":0,"quest_count":0}}

    def call(self,kind,options,*args,expect=0,**changes):
        plan={**self.spec,"algorithm":kind,"options":options,**changes}
        source=json.dumps(plan).encode()
        (self.root/"world.json").write_bytes(source)
        before={p.name:p.read_bytes() for p in self.root.iterdir()}
        out=subprocess.run([ROOT/"mossrail","--workspace",self.root,"procedural","generate","--plan","world.json",*args],
                           capture_output=True,timeout=20)
        self.assertEqual(out.returncode,expect,out.stderr)
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.root.iterdir()})
        parsed=json.loads(out.stdout or out.stderr)
        if expect in (0,3):
            self.assertEqual(parsed["plan_sha256"],hashlib.sha256(source).hexdigest())
        return parsed

    def test_each_algorithm_is_selectable_on_actual_dispatcher(self):
        configurations={
            "perlin":{"scale":7},"simplex":{"scale":7},"voronoi":{"sites":5},
            "cellular":{"fill_ppm":200000,"steps":2},"bsp":{"depth":2},
            "wfc":{"tiles":["A","B"],"adjacency":[{"from":"A","to":"A"},{"from":"A","to":"B"},{"from":"B","to":"B"}],
                   "fixed":[{"at":[0,0],"tile":"A"}]},
        }
        scalars=[]
        for alg,opts in configurations.items():
            with self.subTest(algorithm=alg):
                extra={"walkable":["A","B"]} if alg=="wfc" else {}
                result=self.call(alg,opts,"--require-pass",**extra)
                self.assertTrue(result["passed"])
                self.assertEqual(sum(result["distribution"].values()),256)
                self.assertEqual(result["scene"]["visual"]["camera"]["width"],128)
                self.assertEqual(result["grid"]["width"],16)
                if alg in ("perlin","simplex","voronoi"):
                    scalars.append(result["elevation"])
                    self.assertGreater(len({v for row in result["elevation"] for v in row}),5)
                else:
                    self.assertIsNone(result["elevation"])
        self.assertEqual(len({json.dumps(s) for s in scalars}),3)

    def test_selective_numeric_field_and_fixed_anchors(self):
        opts={"scale":7}
        baseline=self.call("perlin",opts)
        generated=self.call("perlin",opts,"--region","4","4","5","3","--variant","800")
        self.assertEqual(generated["route"]["spawn"],baseline["route"]["spawn"])
        self.assertEqual(generated["route"]["goal"],baseline["route"]["goal"])
        self.assertEqual(generated["ecology"],baseline["ecology"])
        differences=[(x,y) for y in range(16) for x in range(16)
                     if generated["elevation"][y][x]!=baseline["elevation"][y][x]]
        self.assertTrue(differences)
        self.assertEqual(generated["selective"]["changed_cells"],len(differences))
        self.assertTrue(all(4<=x<9 and 4<=y<7 for x,y in differences))

    def test_check_fails_closed_if_a_budget_requires_every_cell(self):
        bad=self.call("bsp",{"depth":1},"--require-pass",
                      minimum_walkable=256,maximum_walkable=256,expect=3)
        self.assertIn("MR_PROC_WALKABLE_RANGE",bad["validation"]["issues"])


if __name__=="__main__":
    unittest.main()
