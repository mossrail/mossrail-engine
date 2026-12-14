"""Exercise exact additive worlds and both actual local native adapters."""

import base64
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path(sys.argv.pop(1)).resolve() if len(sys.argv)>1 else ROOT/"build/engine"
CLI=ROOT/"tools/mossrail_anchored_world.py"
FIXTURE=ROOT/"fixtures/anchored-world"


def read(file):
    return json.loads(file.read_bytes())


def write(file,doc):
    file.write_text(json.dumps(doc),encoding="utf8")
    return file


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


class AnchoredWorld(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.fixtures=self.root/"world"
        shutil.copytree(FIXTURE,self.fixtures)
        self.manifest=self.fixtures/"world.json"
        self.plan=self.fixtures/"plan.json"

    def cli(self,output=None,*,plan=None,native=False,code=0):
        snapshot={p.name:sha(p) for p in self.fixtures.glob("*.json")}
        argv=[sys.executable,CLI,"--manifest",self.manifest,"--plan",plan or self.plan]
        dest=self.root/output if output else None
        if dest is not None:
            argv+=["--out",dest]
        if native:
            argv+=["--engine",ENGINE]
        proc=subprocess.run(argv,cwd=self.root,stdin=subprocess.DEVNULL,capture_output=True,timeout=35)
        self.assertEqual(snapshot,{p.name:sha(p) for p in self.fixtures.glob("*.json")})
        self.assertEqual(code,proc.returncode,(proc.stdout,proc.stderr))
        if code:
            self.assertFalse(proc.stdout)
            return json.loads(proc.stderr)
        self.assertFalse(proc.stderr)
        report=json.loads(proc.stdout)
        if dest is not None:
            self.assertEqual(report,read(dest/"report.json"))
        return report

    def test_microns_additive_cross_parent_and_actual_native_projections(self):
        r=self.cli("output",native=True)
        self.assertEqual("mossrail.anchored-world/v1",r["schema"])
        self.assertEqual(r,self.cli("repeat",native=True))
        steps=[row["result"] for row in r["steps"]]
        self.assertEqual(["base"],steps[0]["tiles"]["active"])
        self.assertEqual(["annex","clone"],steps[1]["tiles"]["loaded"])
        self.assertEqual(["base"],steps[1]["tiles"]["reused"])
        self.assertIn("annex.gate",json.dumps(steps[1]["diff"]["added"]))
        self.assertIn("annex.gate",json.dumps(steps[3]["diff"]["removed"]))
        self.assertIn("base.harbor",json.dumps(steps[3]["diff"]["moved"]))
        world=r["final"]["scene"]
        self.assertEqual(["1000000000000000.000002","0","1000000000000000.000003"],world["origin"])
        self.assertEqual([2.000003,0,1.000001],world["nodes"]["base.harbor"]["position"])
        self.assertEqual([2.000007,0,1.000006],world["nodes"]["base.sign"]["position"])
        self.assertEqual([14.000007,0,1.000006],world["nodes"]["clone.sign"]["position"])
        gate=world["nodes"]["annex.gate"]
        self.assertEqual([2.000009,0,1.000008],gate["position"])
        self.assertEqual("base.harbor",gate["parent"])
        self.assertEqual(["route","persistent"],gate["groups"])
        self.assertEqual("gameplay",gate["layer"])
        self.assertTrue(gate["persistent"])
        self.assertEqual({"base.yard","clone.yard","annex.passage"},{v["id"] for v in world["volumes"]})
        self.assertEqual({"base.floor","base.pillar","clone.floor","clone.pillar","annex.column"},
                         {v["id"] for v in world["boxes"]})
        self.assertEqual({"open":True,"visits":4},r["final"]["state"]["persistent"]["annex.gate"])
        output=self.root/"output"
        projected=read(output/"scene2d.json")
        authored={n["id"]:n for n in projected["nodes"]}
        self.assertEqual("base.harbor",authored["annex.gate"]["parent"])
        self.assertEqual([0.000006,0.000007],authored["annex.gate"]["local"]["position"])
        native=subprocess.run([ENGINE,"scene-graph","resolve",output/"scene2d.json"],cwd=self.root,
                              stdin=subprocess.DEVNULL,capture_output=True,timeout=15)
        self.assertEqual(0,native.returncode,native.stderr)
        self.assertEqual(json.loads(native.stdout),r["native"]["scene2d"])
        boxes=read(output/"space3d.json")["boxes"]
        self.assertEqual({v["id"] for v in world["boxes"]},{b["id"] for b in boxes})
        self.assertEqual([320,180],r["native"]["space3d"]["size"])
        self.assertEqual(r["native"]["space3d"]["sha256"],sha(output/"space3d.png"))
        with Image.open(output/"space3d.png") as png:
            self.assertEqual((320,180),png.size)
            self.assertGreater(len(png.getcolors(maxcolors=320*180)),2)
            oracle=subprocess.run([ENGINE,"workshop","session3d","--in",output/"space3d.json"],
                cwd=self.root,input=b'{"action":"idle","ticks":1,"frame":true}\n{"end":true}\n',
                capture_output=True,timeout=15)
            self.assertEqual(0,oracle.returncode,oracle.stderr)
            definition,frame,_=map(json.loads,oracle.stdout.splitlines())
            self.assertEqual(frame["state"]["tick"],r["native"]["space3d"]["tick"])
            indexed=base64.b64decode(frame["indexed_frame"],validate=True)
            palette=[bytes(pixel) for pixel in definition["palette"]]
            self.assertEqual(png.convert("RGB").tobytes(),b"".join(palette[i] for i in indexed))
        self.assertEqual({p.name:sha(p) for p in output.iterdir()},
                         {p.name:sha(p) for p in (self.root/"repeat").iterdir()})

    def test_transition_midpoint_blends_independent_native_endpoints(self):
        planned=read(self.plan)
        start,end=planned["steps"][0],planned["steps"][1]
        start_plan=write(self.root/"old.json",{"version":1,"steps":[start]})
        end_plan=write(self.root/"new.json",{"version":1,"steps":[end]})
        blend_plan=write(self.root/"blend.json",{"version":1,"steps":[
            start,{**end,"transition":{"ticks":12}}]})
        self.cli("old",plan=start_plan,native=True)
        self.cli("new",plan=end_plan,native=True)
        transition=self.cli("blend",plan=blend_plan,native=True)["native"]["transition"]
        self.assertEqual((12,.5),(transition["ticks"],transition["weight"]))
        image=self.root/"blend"/transition["file"]
        self.assertEqual(transition["sha256"],sha(image))
        with Image.open(self.root/"old/space3d.png") as old, Image.open(self.root/"new/space3d.png") as new:
            self.assertNotEqual(old.tobytes(),new.tobytes())
            with Image.open(image) as actual:
                self.assertEqual(Image.blend(old,new,.5).tobytes(),actual.tobytes())

    def test_partial_save_restore_requires_valid_checksum_and_manifest(self):
        r=self.cli()
        saved=next(row["result"] for row in r["steps"] if row["type"]=="save")
        self.assertEqual(1,saved["payload"]["version"])
        self.assertEqual(sha(self.manifest),saved["payload"]["manifest_sha256"])
        self.assertEqual({"open":True,"visits":4},saved["payload"]["persistent"]["annex.gate"])
        self.assertNotIn("nodes",saved["payload"])
        self.assertNotIn("origin",saved["payload"])
        restored=read(self.plan)
        load_all=restored["steps"][1]
        restored["steps"]=[load_all,restored["steps"][3],{"type":"restore","snapshot":saved},
                            {"type":"inspect"}]
        replay=self.cli(plan=write(self.root/"restore.json",restored))
        self.assertNotIn("annex.gate",replay["final"]["scene"]["nodes"])
        self.assertEqual(r["final"]["state"],replay["final"]["state"])
        tamper=dict(saved)
        tamper["sha256"]="0"*64
        restored["steps"][2]["snapshot"]=tamper
        error=self.cli("tampered",plan=write(self.root/"tamper.json",restored),code=2)
        self.assertFalse((self.root/"tampered").exists())
        self.assertEqual("MR_WORLD_STATE",error["diagnostic"])
        replaced=read(self.manifest)
        replaced["global"]["phase"]="different-world-pin"
        write(self.manifest,replaced)
        error=self.cli("wrong-world",plan=self.root/"restore.json",code=2)
        self.assertEqual("MR_WORLD_STATE",error["diagnostic"])
        self.assertFalse((self.root/"wrong-world").exists())

    def test_late_bad_reference_and_unpinned_fragment_leave_no_output(self):
        minimal=read(self.plan)
        bad=read(self.plan)["steps"][0]
        minimal["steps"]=[bad,{**bad,"active":["annex"]}]
        error=self.cli("missing",plan=write(self.root/"missing.json",minimal),code=2)
        self.assertIn("MR_ANCHORED_REFERENCE",json.dumps(error))
        self.assertFalse((self.root/"missing").exists())
        # A fragment that was never selected in this run is not parsed or
        # substituted. Exact pin validation only fails when it is selected.
        (self.fixtures/"annex.json").write_text("not the pinned fragment",encoding="utf8")
        minimal["steps"]=[bad]
        clean=self.cli("good",plan=write(self.root/"base-only.json",minimal))
        self.assertEqual(["base"],clean["steps"][0]["result"]["tiles"]["loaded"])
        self.assertFalse((self.root/"missing").exists())
        error=self.cli("not-pinned",code=2)
        self.assertIn("PIN",json.dumps(error))
        self.assertFalse((self.root/"not-pinned").exists())
        original=(self.root/"good/report.json").read_bytes()
        self.cli("good",plan=self.root/"base-only.json",code=2)
        self.assertEqual(original,(self.root/"good/report.json").read_bytes())


if __name__=="__main__":
    unittest.main()
