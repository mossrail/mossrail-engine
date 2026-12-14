"""Exercise state blending, weighted skinning, IK, retarget and native previews."""

import copy
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else ROOT/"build/engine"
PROFILE = ROOT/"fixtures/animation2d/harpia.json"
RIG = ROOT/"demos/studio/harpia-mesh.rig.json"
PALETTE = ROOT/"demos/studio/ponte-mesh.scene.json"


def read(file):
    return json.loads(file.read_bytes())


def write(file,obj):
    file.write_text(json.dumps(obj,ensure_ascii=False),encoding="utf8")
    return file


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


class Animation2D(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.original={p:digest(p) for p in (RIG,PALETTE,PROFILE)}

    def sample(self,profile=PROFILE,*,target=None,output=None,code=0):
        args=[ENGINE,"animation-2d","sample",profile,"--rig",RIG]
        if target:
            args+=["--target-rig",target]
        if output is not None:
            args+=["--palette",PALETTE,"--out",self.root/output]
        proc=subprocess.run(args,cwd=self.root,stdin=subprocess.DEVNULL,capture_output=True,timeout=30)
        self.assertEqual(self.original,{p:digest(p) for p in self.original})
        self.assertEqual(code,proc.returncode,(proc.stdout,proc.stderr))
        if code:
            self.assertEqual(b"",proc.stdout)
            return proc.stderr.decode()
        return json.loads(proc.stdout)

    def test_crossfade_layers_skin_and_native_onion_preview(self):
        result=self.sample(output="frames")
        self.assertTrue(result["ok"])
        self.assertEqual(result,self.sample(output="repeat"))
        frames=result["frames"]
        self.assertEqual(list(range(6)),[row["frame"] for row in frames])
        self.assertEqual({"rest":1},{s["clip"]:s["weight"] for s in frames[0]["samples"]})
        cross={s["clip"]:s["weight"] for s in frames[1]["samples"]}
        for clip,weight in {"rest":0.75,"flight":0.125,"brake":0.125}.items():
            self.assertAlmostEqual(weight,cross[clip])
        self.assertTrue(any(row["pose"].get("meshes") for row in frames))
        cues=[(row["frame"],cue["clip"],cue["event"]["id"]) for row in frames for cue in row["events"]]
        self.assertEqual([(0,"rest","harpia-contact"),(1,"brake","harpia-contact")],cues)
        manual=frames[4]["pose"]
        self.assertLess(math.dist(manual["bones"]["right-toe"]["at"],[164,126]),1e-5)
        for a,b in (("right-hip","right-knee"),("right-knee","right-toe")):
            self.assertAlmostEqual(9,math.dist(manual["bones"][a]["at"],manual["bones"][b]["at"]),places=5)
        base=read(PROFILE)
        del base["frames"][4]["layers"]
        unlayered=self.sample(write(self.root/"unlayered.json",base))
        other=unlayered["frames"][4]["pose"]["bones"]
        self.assertNotEqual(other["wing"]["angle"],manual["bones"]["wing"]["angle"])
        self.assertEqual(other["left-knee"],manual["bones"]["left-knee"])

        preview=result["preview"]
        self.assertEqual([320,180],preview["size"])
        self.assertTrue(preview["onion"])
        self.assertEqual([1,4],[row["index"] for row in preview["frames"]])
        shade_diff=False
        for row in preview["frames"]:
            plain=self.root/"frames"/row["file"]
            onion=self.root/"frames"/row["onion_file"]
            self.assertEqual(row["sha256"],digest(plain))
            self.assertEqual(row["onion_sha256"],digest(onion))
            self.assertEqual(digest(plain),digest(self.root/"repeat"/row["file"]))
            self.assertEqual(digest(onion),digest(self.root/"repeat"/row["onion_file"]))
            with Image.open(plain) as im, Image.open(onion) as ghost:
                a, b=im.convert("RGBA").getchannel("A"),ghost.convert("RGBA").getchannel("A")
                self.assertEqual((320,180),im.size)
                self.assertGreater(a.histogram()[255],0)
                self.assertGreater(a.histogram()[0],0)
                shade_diff|=sum(b.histogram()[1:255])>0
        self.assertTrue(shade_diff)
        baseline=read(PROFILE)
        baseline["onion"]=False
        off=self.sample(write(self.root/"no-onion.json",baseline),output="clean")
        self.assertFalse(off["preview"]["onion"])
        self.assertEqual(frames,off["frames"])
        for overlay,single in zip(preview["frames"],off["preview"]["frames"],strict=True):
            self.assertNotIn("onion_file",single)
            self.assertEqual(overlay["sha256"],single["sha256"])
        self.assertEqual([],list((self.root/"clean").glob("onion-*.png")))

    def test_retarget_keeps_target_limb_lengths_and_mapped_angle(self):
        def rename(value):
            if isinstance(value,dict):
                return {rename(k):rename(v) for k,v in value.items()}
            if isinstance(value,list):
                return [rename(v) for v in value]
            return "outer-wing" if value=="wingtip" else value
        rig=rename(read(RIG))
        next(b for b in rig["bones"] if b["id"]=="outer-wing")["offset"]=[14,1]
        for local in rig["assets"].values():
            dest=self.root/local
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(RIG.parent/local,dest)
        target=write(self.root/"target.rig.json",rig)
        base=read(PROFILE)
        for frame in base["frames"]:
            frame.pop("layers",None)
            frame.pop("ik",None)
        vanilla=self.sample(write(self.root/"source.json",base))
        edited=copy.deepcopy(base)
        edited["retarget"]={bone["id"]:("wingtip" if bone["id"]=="outer-wing" else bone["id"])
                            for bone in rig["bones"]}
        result=self.sample(write(self.root/"mapped.json",edited),target=target,output="retarget")
        self.assertTrue(result["ok"])
        for before,after in zip(vanilla["frames"],result["frames"],strict=True):
            src,dst=before["pose"]["bones"],after["pose"]["bones"]
            self.assertIn("outer-wing",dst)
            self.assertNotIn("wingtip",dst)
            self.assertAlmostEqual(src["wingtip"]["angle"],dst["outer-wing"]["angle"])
            self.assertAlmostEqual(math.hypot(14,1),math.dist(dst["outer-wing"]["at"],dst["wing"]["at"]),places=6)

    def test_invalid_preview_and_chain_fail_without_output(self):
        profile=read(PROFILE)
        profile["preview"]=[1,1]
        self.sample(write(self.root/"duplicate.json",profile),output="duplicate",code=1)
        self.assertFalse((self.root/"duplicate").exists())
        profile=read(PROFILE)
        profile["frames"][4]["ik"][0]["bones"][1]="left-knee"
        self.sample(write(self.root/"broken-chain.json",profile),output="invalid",code=1)
        self.assertFalse((self.root/"invalid").exists())


if __name__=="__main__":
    unittest.main()
