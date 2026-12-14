"""State snapshots, diff identity and a real stitched 3D crossfade."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path(sys.argv.pop(1)).resolve() if len(sys.argv)>1 else ROOT/"build/engine"
sys.path.insert(0,str(ROOT/"tools"))
from mossrail_anchored_state import WorldState,scene_diff
from mossrail_document import Fault


class State(unittest.TestCase):
    def test_pinned_partial_state_and_detachment(self):
        one=WorldState("1"*64,{"light":True})
        current=one.update({"weather":"dry"},{"a.win":{"open":1}},{"a.win"})
        current["persistent"]["a.win"]["open"]=2
        with self.assertRaises(Fault):
            one.update({"weather":"snow"},{"b.door":{}},{"a.win"})
        self.assertEqual(one.inspect(),{"global":{"light":True,"weather":"dry"},
                                        "persistent":{"a.win":{"open":1}}})
        saved=one.save()
        two=WorldState("1"*64,{})
        self.assertEqual(two.restore(saved,{"a.win"}),one.inspect())
        tampered=deepcopy(saved)
        tampered["payload"]["global"]["light"]=False
        for wrong in (tampered,saved):
            other=WorldState("2"*64,{})
            with self.assertRaises(Fault):
                other.restore(wrong,{"a.win"})
            self.assertEqual(other.inspect()["global"],{})
        with self.assertRaises(Fault):
            two.restore(saved,set())
        with self.assertRaises(Fault):
            two.update({str(i):["m"*8192 for _ in range(20)] for i in range(10)}, {},set())
        a={"a.win":{"position":[1,2,3]}};b={"a.win":{"position":[0,2,3]}}
        df=scene_diff(a,b)
        df["moved"][0]["before"].clear()
        self.assertEqual(a["a.win"]["position"],[1,2,3])

    def test_native_transition_between_two_pinned_additive_scenes(self):
        source=ROOT/"fixtures/anchored-world"
        plan=json.loads((source/"plan.json").read_bytes())
        indexes=[i for i,row in enumerate(plan["steps"]) if row["type"]=="load"]
        plan["steps"][indexes[1]]["transition"]={"ticks":12}
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            f=p/"plan.json"
            f.write_text(json.dumps(plan))
            a=subprocess.run([sys.executable,ROOT/"tools/mossrail_anchored_world.py",
                              "--manifest",source/"world.json","--plan",f,"--engine",ENGINE,
                              "--out",p/"out"],cwd=ROOT,capture_output=True,timeout=30)
            self.assertEqual(a.returncode,0,a.stderr.decode())
            report=json.loads(a.stdout)
            transition=report["native"]["transition"]
            self.assertEqual((transition["ticks"],transition["weight"]),(12,.5))
            import hashlib
            from PIL import Image
            image=p/"out"/transition["file"]
            self.assertEqual(hashlib.sha256(image.read_bytes()).hexdigest(),transition["sha256"])
            self.assertNotEqual(transition["sha256"],report["native"]["space3d"]["sha256"])
            with Image.open(image) as img:
                self.assertEqual(img.size,(320,180))


if __name__=="__main__":
    unittest.main()
