"""Production tiled navigation CLI with authored convex portals and local streams."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
FIXTURE=ROOT/"fixtures/nav-world"
CLI=ROOT/"tools/mossrail_navigation_world.py"


def read(file):
    return json.loads(file.read_bytes())


def write(file,data):
    file.write_text(json.dumps(data),encoding="utf8")
    return file


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


class NavigationWorld(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.world=self.root/"world"
        shutil.copytree(FIXTURE,self.world)
        self.manifest=self.world/"world.json"
        self.plan=self.world/"route-plan.json"

    def invoke(self,plan=None,out=None,*,code=0):
        inputs={p.name:sha(p) for p in self.world.glob("*.json")}
        argv=[sys.executable,CLI,"--manifest",self.manifest,"--plan",plan or self.plan]
        if out is not None:
            argv+=["--out",self.root/out]
        proc=subprocess.run(argv,cwd=self.root,stdin=subprocess.DEVNULL,capture_output=True,timeout=20)
        self.assertEqual(inputs,{p.name:sha(p) for p in self.world.glob("*.json")})
        self.assertEqual(code,proc.returncode,(proc.stdout,proc.stderr))
        if not code:
            self.assertEqual(b"",proc.stderr)
            if out is not None:
                self.assertEqual(proc.stdout,(self.root/out).read_bytes())
            return json.loads(proc.stdout)
        self.assertEqual(b"",proc.stdout)
        return json.loads(proc.stderr)

    def test_qualified_shared_portal_elevation_cost_and_modes(self):
        result=self.invoke(out="report.json")
        self.assertEqual(result,self.invoke())
        self.assertEqual("mossrail.navigation-world/v1",result["schema"])
        self.assertEqual(sha(self.plan),result["plan_sha256"])
        initial=result["initial"]
        self.assertEqual(["ground","tower"],initial["active"])
        self.assertEqual(["ground","tower"],initial["loaded"])
        self.assertEqual(sum((self.world/(name+".json")).stat().st_size for name in initial["active"]),
                         initial["active_bytes"])
        for row in read(self.manifest)["tiles"]:
            self.assertEqual(sha(self.world/row["path"]),row["sha256"])
        steps=[row["result"] for row in result["steps"]]
        route=steps[0]
        self.assertTrue(route["reachable"])
        self.assertEqual(["ground.entry","ground.hub","ground.exit","tower.landing","tower.roof"],route["nodes"])
        self.assertEqual(10000,route["cost"])
        self.assertEqual(["portal","portal","off_mesh","portal"],[edge["kind"] for edge in route["edges"]])
        self.assertEqual([1.0,0.0,0.5],route["edges"][0]["point"])
        stairs=[point for point in route["waypoints"] if point.get("edge")=="stairs"]
        self.assertEqual([{"edge":"stairs","kind":"off_mesh_start","point":[2.5,0.0,0.5]},
                          {"edge":"stairs","kind":"off_mesh_end","point":[3.5,3.0,0.5]}],stairs)
        flow=steps[1]
        self.assertEqual(10000,flow["costs"]["ground.entry"])
        self.assertEqual("ground.hub",flow["steps"]["ground.entry"])
        self.assertEqual(0,flow["costs"]["tower.roof"])
        for index,mode in enumerate(("water","air","vehicle"),2):
            self.assertTrue(steps[index]["reachable"])
            self.assertEqual(1000,steps[index]["cost"])
            self.assertEqual([f"ground.{mode}-west",f"ground.{mode}-east"],steps[index]["nodes"])
        self.assertFalse(steps[5]["reachable"])
        before,after=steps[6],steps[8]
        self.assertFalse(before["topology_changed"])
        self.assertFalse(after["topology_changed"])
        self.assertEqual(["ground.hub"],before["obstacles"]["added"])
        self.assertEqual(["ground.hub"],after["obstacles"]["removed"])
        self.assertEqual((1,2),(before["obstacles"]["generation"],after["obstacles"]["generation"]))
        self.assertFalse(steps[7]["reachable"])
        self.assertEqual(route["nodes"],steps[9]["nodes"])
        self.assertEqual(route["cost"],steps[9]["cost"])
        update=steps[11]
        self.assertTrue(update["topology_changed"])
        self.assertEqual(["annex"],update["tiles"]["loaded"])
        self.assertEqual(["tower"],update["tiles"]["unloaded"])
        self.assertEqual(["ground"],update["tiles"]["reused"])
        self.assertEqual(2000,steps[12]["cost"])
        self.assertFalse(steps[13]["reachable"])

    def test_crowd_reservations_never_overlap_or_swap_edges(self):
        crowd=next(s["result"] for s in self.invoke()["steps"] if s["type"]=="crowd")
        self.assertEqual(["a","b"],crowd["priority"])
        self.assertEqual("deadlock",crowd["status"])
        self.assertGreater(crowd["ticks_simulated"],0)
        self.assertTrue(any(row["moves"] for row in crowd["timeline"]))
        self.assertTrue(any(row["waiting"] for row in crowd["timeline"]))
        for frame in crowd["timeline"]:
            nodes=list(frame["positions"].values())
            self.assertEqual(len(set(nodes)),len(nodes))
            edges={(move["from"],move["to"]) for move in frame["moves"]}
            self.assertTrue(all((b,a) not in edges for a,b in edges))

    def test_corrupt_inactive_tile_is_ignored_until_activation_and_not_published(self):
        (self.world/"annex.json").write_text("corrupt inactive bytes",encoding="utf8")
        smoke=write(self.root/"lazy.json",{
            "version":1,"initial_active":["ground"],"steps":[
                {"type":"route","src":"ground.entry","dst":"ground.exit","mode":"walk"}]})
        before=self.invoke(smoke,out="first.json")
        self.assertEqual(["ground"],before["initial"]["loaded"])
        self.assertTrue(before["steps"][0]["result"]["reachable"])
        fault=self.invoke(out="must-not-exist.json",code=2)
        self.assertEqual("MR_NAV_TILE_PIN",fault["diagnostic"])
        self.assertFalse((self.root/"must-not-exist.json").exists())
        self.assertEqual(before,self.invoke(smoke))
        old=(self.root/"first.json").read_bytes()
        self.invoke(smoke,out="first.json",code=2)
        self.assertEqual(old,(self.root/"first.json").read_bytes())

    def test_nonmanifold_shared_edge_with_valid_pin_is_rejected(self):
        ground_file=self.world/"ground.json"
        bad=read(ground_file)
        duplicate={**bad["regions"][0],"id":"extra"}
        bad["regions"].append(duplicate)
        write(ground_file,bad)
        manifest=read(self.manifest)
        next(row for row in manifest["tiles"] if row["id"]=="ground")["sha256"]=sha(ground_file)
        write(self.manifest,manifest)
        result=self.invoke(out="failed-mesh.json",code=2)
        self.assertRegex(result["diagnostic"],r"MR_NAV_(MESH|GEOMETRY)")
        self.assertFalse((self.root/"failed-mesh.json").exists())


if __name__=="__main__":
    unittest.main()
