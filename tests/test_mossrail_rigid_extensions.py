"""Real rigid-shape-2d CLI checks for native shape, platform and joint extensions."""

import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path(sys.argv.pop(1)).resolve() if len(sys.argv)>1 else ROOT/"build/engine"
FIXTURES=ROOT/"fixtures/rigid-extensions"


def body(frame,identity):
    return next(row for row in frame["bodies"] if row["id"]==identity)


def pair(row):
    return {row["a"],row["b"]}


class RigidExtensions(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root=Path(directory.name)

    def scene(self,name):
        return json.loads((FIXTURES/name).read_bytes())

    def run_case(self,source,*,code=0):
        if not isinstance(source,Path):
            file=self.root/"scenario.json"
            file.write_text(json.dumps(source),encoding="utf8")
        else:
            file=source
        pinned=file.read_bytes()
        proc=subprocess.run([ENGINE,"rigid-shape-2d",file],cwd=self.root,stdin=subprocess.DEVNULL,
                            capture_output=True,timeout=20)
        self.assertEqual(pinned,file.read_bytes())
        self.assertEqual(code,proc.returncode,(proc.stdout,proc.stderr))
        if code:
            self.assertEqual(b"",proc.stdout)
            return proc.stderr.decode()
        self.assertFalse(proc.stderr)
        return proc.stdout

    def sample(self,source):
        return json.loads(self.run_case(source))["samples"]

    def test_sensor_lifecycle_has_no_impulse_and_one_shot_force_obeys_mass(self):
        scenario=FIXTURES/"sensors-force.json"
        recorded=self.run_case(scenario)
        self.assertEqual(recorded,self.run_case(scenario))
        frames=json.loads(recorded)["samples"]
        changes=[(hit["tick"],hit["type"]) for row in frames
                 for hit in row.get("sensor_events",[]) if pair(hit)=={1,2}]
        self.assertEqual(["begin","end"],[kind for _,kind in changes])
        self.assertGreater(changes[1][0],changes[0][0])
        self.assertTrue(all(body(row,1)["velocity"]==[6,0] for row in frames))
        self.assertTrue(all(not any(pair(c)=={1,2} for c in row["contacts"]) for row in frames))
        self.assertGreater(body(frames[-1],1)["center"][0],4)
        self.assertAlmostEqual(120/2/60,body(frames[0],3)["velocity"][0],places=9)
        self.assertAlmostEqual(body(frames[0],3)["velocity"][0],body(frames[-1],3)["velocity"][0],places=9)

    def test_kinematic_push_and_one_way_platform_direction(self):
        frames=self.sample(FIXTURES/"platforms.json")
        player=[(row,body(row,1)) for row in frames]
        self.assertTrue(any(p["center"][1]<-1.5 and p["velocity"][1]<0 for _,p in player))
        one_way=[(row,p) for row,p in player if any(pair(c)=={1,2} for c in row["contacts"])]
        self.assertTrue(one_way)
        self.assertTrue(all(p["center"][1]<0 for _,p in one_way))
        self.assertGreater(one_way[0][0]["tick"],60)
        self.assertAlmostEqual(-1,body(frames[-1],1)["center"][1],delta=.05)
        self.assertAlmostEqual(0,body(frames[-1],1)["velocity"][1],delta=.2)
        self.assertTrue(all(body(row,3)["velocity"]==[4,0] for row in frames))
        self.assertAlmostEqual(16+4*140/60,body(frames[-1],3)["center"][0],places=7)
        self.assertTrue(any(pair(c)=={3,4} for row in frames for c in row["contacts"]))
        self.assertGreater(body(frames[-1],4)["center"][0],22)

    def test_convex_compound_gap_and_spring_rope_limits(self):
        path=FIXTURES/"convex-joints.json"
        frames=self.sample(path)
        self.assertEqual(self.run_case(path),self.run_case(path))
        self.assertTrue(all(not any(pair(c)=={1,2} for c in row["contacts"]) for row in frames))
        self.assertGreater(body(frames[-1],2)["center"][1],4)
        self.assertTrue(any(pair(c)=={1,3} for row in frames for c in row["contacts"]))
        self.assertTrue(any(pair(c)=={4,5} for row in frames for c in row["contacts"]))
        self.assertLess(body(frames[-1],3)["center"][1],0)
        self.assertLess(body(frames[-1],5)["center"][1],0)
        spring=[math.dist(body(s,6)["center"],body(s,7)["center"]) for s in frames]
        self.assertLess(min(spring),8)
        self.assertLess(abs(spring[-1]-5),2)
        rope=[math.dist(body(s,8)["center"],body(s,9)["center"]) for s in frames]
        self.assertLess(rope[0],3.2) # slack permits initial expansion
        self.assertGreater(max(rope),4.8)
        self.assertLess(max(rope),5.1)

    def test_dynamic_polygon_and_compound_have_native_rotational_inertia(self):
        doc={"config":{"gravity":[0,0]},"ticks":1,"sample_every":1,"joints":[],
             "bodies":[
               {"id":1,"mass":2,"center":[0,0],"shape":{"type":"polygon",
                    "vertices":[[-1,-1],[1,-1],[1,1],[-1,1]]}},
               {"id":2,"mass":2,"center":[20,0],"shape":{"type":"compound","parts":[
                    {"type":"circle","radius":1,"offset":[-3,0]},
                    {"type":"circle","radius":1,"offset":[3,0]}]}}],
             "actions":[{"tick":1,"id":1,"angular_impulse":4},{"tick":1,"id":2,"angular_impulse":19}]}
        frame=self.sample(doc)[0]
        self.assertAlmostEqual(3,body(frame,1)["angular_velocity"],places=8)
        self.assertAlmostEqual(1,body(frame,2)["angular_velocity"],places=8)
        self.assertEqual([0,0],body(frame,1)["center"])
        self.assertEqual([20,0],body(frame,2)["center"])

    def test_invalid_shape_and_flags_fail_without_partial_output(self):
        doc=self.scene("convex-joints.json")
        doc["bodies"][3]["shape"]["vertices"]=[[-2,-1],[2,-1],[0,0],[2,1],[-2,1]]
        self.assertIn("rigid-shape-2d",self.run_case(doc,code=2))
        doc=self.scene("platforms.json")
        doc["bodies"][1]["angle"]=0.4
        self.assertIn("rigid-shape-2d",self.run_case(doc,code=2))
        doc=self.scene("platforms.json")
        doc["bodies"][2]["mass"]=1
        self.assertIn("rigid-shape-2d",self.run_case(doc,code=2))


if __name__=="__main__":
    unittest.main()
