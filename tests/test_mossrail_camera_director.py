"""Run the real 3D camera director and compare it to independent native samples."""

import base64
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path(sys.argv.pop(1)).resolve() if len(sys.argv)>1 else ROOT/"build/engine"
WORLD=ROOT/"fixtures/camera-director/terrace.json"
PROFILE=ROOT/"fixtures/camera-director/profile.json"


def read(file):
    return json.loads(file.read_bytes())


def write(file,doc):
    file.write_text(json.dumps(doc),encoding="utf-8")
    return file


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def rgb(file):
    with Image.open(file) as im:
        return im.convert("RGB")


class CameraDirector(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.pins={p:digest(p) for p in (WORLD,PROFILE)}

    def cli(self,name,profile=PROFILE,*,code=0):
        output=self.root/name
        process=subprocess.run([sys.executable,ROOT/"tools/mossrail_camera.py","--engine",ENGINE,
                                "--world",WORLD,"--profile",profile,"--out",output],
                               cwd=self.root,stdin=subprocess.DEVNULL,capture_output=True,timeout=35)
        self.assertEqual(self.pins,{p:digest(p) for p in (WORLD,PROFILE)})
        self.assertEqual(code,process.returncode,(process.stdout,process.stderr))
        if code:
            self.assertFalse(output.exists())
            return process
        return output,read(output/"report.json")

    def native(self,commands):
        proc=subprocess.run([ENGINE,"workshop","session3d","--in",WORLD],cwd=self.root,
                            input="".join(json.dumps(q)+"\n" for q in commands),
                            text=True,capture_output=True,timeout=25)
        self.assertEqual(0,proc.returncode,proc.stderr)
        return [json.loads(line) for line in proc.stdout.splitlines()]

    @staticmethod
    def input_one():
        return [{**row,"ticks":1,"frame":False} for row in read(PROFILE)["input"] for _ in range(row["ticks"])]

    def test_priority_projection_camera_collision_and_live_native_images(self):
        output,report=self.cli("pip")
        same,repeat=self.cli("repeat")
        self.assertEqual(report,repeat)
        self.assertEqual({p.name:digest(p) for p in output.iterdir()},
                         {p.name:digest(p) for p in same.iterdir()})
        self.assertEqual("mossrail.camera-run/v1",report["schema"])
        timeline=report["timeline"]
        self.assertEqual(list(range(12)),[row["frame"] for row in timeline])
        self.assertEqual(["follow","eyes","rail","follow"],
                         [timeline[i]["decision"]["main"]["camera"] for i in (0,4,7,10)])
        self.assertEqual(["map","angled-map","map"],
                         [timeline[i]["decision"]["mini"]["camera"] for i in (0,7,10)])
        first=timeline[0]
        self.assertEqual("camera-wall",first["decision"]["main"]["obstruction"])
        self.assertGreater(first["cameras"]["main"]["eye"][2],-3.4)
        self.assertEqual("perspective",first["cameras"]["main"]["projection"])
        self.assertEqual("orthographic",first["cameras"]["mini"]["projection"])
        self.assertIsNotNone(timeline[3]["decision"]["main"]["blend"])
        self.assertTrue(timeline[4]["cameras"]["main"]["hide_player"])
        self.assertNotEqual(timeline[6]["cameras"]["main"]["eye"],timeline[8]["cameras"]["main"]["eye"])
        self.assertNotEqual(timeline[0]["cameras"]["main"]["fov"],timeline[10]["cameras"]["main"]["fov"])

        # Run native session alone, then insert camera-only queries for a
        # captured tick. Additional view reads must not advance gameplay.
        commands=self.input_one()
        ordinary=self.native(commands)
        self.assertEqual([r["state"]["position"] for r in ordinary[1:]],
                         [r["position"] for r in timeline])
        self.assertEqual([r["state"]["yaw"] for r in ordinary[1:]],[r["yaw"] for r in timeline])
        tick=7
        requested=[{"action":"camera-view","camera_view":timeline[tick]["cameras"][key]}
                   for key in ("main","mini")]
        with_views=self.native(commands[:tick+1]+requested+commands[tick+1:])
        for sample in with_views[tick+2:tick+4]:
            self.assertTrue(sample["ok"])
            self.assertEqual(tick+1,sample["next_tick"])
        self.assertEqual(ordinary,with_views[:tick+2]+with_views[tick+4:])
        captured=next(c for c in report["captures"] if c["frame"]==tick)
        for channel,sample in zip(("main","mini"),with_views[tick+2:tick+4],strict=True):
            image=rgb(output/captured["views"][channel]["file"])
            native_indexes=base64.b64decode(sample["indexed_frame"],validate=True)
            palette=[bytes(px) for px in ordinary[0]["palette"]]
            self.assertEqual(b"".join(palette[i] for i in native_indexes),image.tobytes())

    def test_pip_and_split_are_pixel_exact_and_invalid_layout_is_atomic(self):
        output,report=self.cli("pip")
        self.assertEqual([0,4,7,10],[cap["frame"] for cap in report["captures"]])
        for cap in report["captures"]:
            main=rgb(output/cap["views"]["main"]["file"])
            mini=rgb(output/cap["views"]["mini"]["file"])
            self.assertNotEqual(main.tobytes(),mini.tobytes())
            self.assertEqual((320,180),main.size)
            for item in cap["views"].values():
                self.assertEqual(item["sha256"],digest(output/item["file"]))
            main.paste(mini.resize((88,50),Image.Resampling.NEAREST),(224,8))
            composite=output/cap["composite"]
            self.assertEqual(cap["sha256"],digest(composite))
            self.assertEqual(main.tobytes(),rgb(composite).tobytes())

        profile=read(PROFILE)
        profile["layout"]=[{"channel":"main","x":0,"y":0,"w":160,"h":180},
                           {"channel":"mini","x":160,"y":0,"w":160,"h":180}]
        profile["capture"]=[7]
        sample,split=self.cli("split",write(self.root/"split.json",profile))
        frame=split["captures"][0]
        composite=rgb(sample/frame["composite"])
        for channel,x in (("main",0),("mini",160)):
            expected=rgb(sample/frame["views"][channel]["file"]).resize((160,180),Image.Resampling.NEAREST)
            self.assertEqual(expected.tobytes(),composite.crop((x,0,x+160,180)).tobytes())
        profile["layout"][1]["w"]=161
        self.cli("bad",write(self.root/"bad-layout.json",profile),code=2)


if __name__=="__main__":
    unittest.main()
