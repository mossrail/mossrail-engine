"""Continuous translating AABB queries against thin walls and masks."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path(sys.argv.pop(1)).resolve() if len(sys.argv)>1 else ROOT/"build/engine"
SHAPES=[
    {"id":7,"box":[30,0,.2,40],"layer":1,"mask":8},
    {"id":3,"box":[30,0,.2,40],"layer":1,"mask":8},
    {"id":8,"box":[12,0,.1,40],"area":True,"layer":2,"mask":8}]


class ShapeCast(unittest.TestCase):
    def query(self,queries,code=0):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"cast.json"
            p.write_text(json.dumps({"colliders":SHAPES,"queries":queries}))
            proc=subprocess.run([ENGINE,"physics-query",p],capture_output=True,timeout=15)
        self.assertEqual(proc.returncode,code,proc.stderr.decode())
        if code:
            self.assertFalse(proc.stdout)
            return
        return json.loads(proc.stdout)["results"]

    def test_thin_wall_nearest_ties_and_sensor_masks(self):
        q={"type":"shape_cast","box":[0,4,2,2],"delta":[12000,0],"source_layer":8}
        hit,excluded,area,mask=self.query([q,{**q,"exclude":[3]},
          {**q,"mask":2,"areas":True,"bodies":False},{**q,"source_layer":4}])
        self.assertEqual({k:hit[k] for k in ("id","normal","area")},
                         {"id":3,"normal":[-1.,0.],"area":False})
        self.assertAlmostEqual(hit["fraction"],28/12000,places=15)
        self.assertAlmostEqual(hit["position"][0],28,places=12)
        self.assertEqual(hit["position"][1],4)
        self.assertEqual(excluded["id"],7)
        self.assertEqual(area["id"],8)
        self.assertAlmostEqual(area["fraction"],10/12000)
        self.assertIsNone(mask)

    def test_inside_touch_and_invalid(self):
        q={"type":"shape_cast","box":[30,10,1,1],"delta":[1,0]}
        around=self.query([q,{**q,"hit_from_inside":True},
               {**q,"box":[28,10,2,1]},{**q,"box":[28,10,2,1],"delta":[-1,0]}])
        self.assertIsNone(around[0])
        self.assertEqual(around[1]["fraction"],0)
        self.assertEqual(around[1]["normal"],[0,0])
        self.assertEqual(around[2]["fraction"],0)
        self.assertEqual(around[2]["normal"],[-1,0])
        self.assertIsNone(around[3])
        self.query([{**q,"box":[0,0,0,10]}],2)


if __name__=="__main__":
    unittest.main()
