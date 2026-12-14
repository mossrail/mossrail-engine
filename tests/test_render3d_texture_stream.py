#!/usr/bin/env python3
"""Virtual texture residency and exact texels from existing Mossrail assets."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))

from PIL import Image
from mossrail_document import Fault
from mossrail_render3d_texture_stream import SCHEMA, TextureStream

ART=ROOT/"fixtures/workshop"


def record(file,mip,x,y,path=None):
    return {"mip":mip,"x":x,"y":y,"path":path or file.name,
            "sha256":sha256(file.read_bytes()).hexdigest()}


def manifest(pages, *, width=108, height=36, levels=1, edge=36):
    return {"schema":SCHEMA,"width":width,"height":height,"page_size":edge,"levels":levels,"pages":pages}


class TextureStreamTest(unittest.TestCase):
    def test_real_pixels_and_lru_order(self):
        pages=[record(ART/n,0,i,0,"fixtures/workshop/"+n) for i,n in enumerate(
            ("courier-front.png","courier-side.png","courier-front.png"))]
        size=36*36*4
        stream=TextureStream(ROOT,manifest(pages),2*size)
        first=stream.load(0,0,0)
        self.assertEqual(first.rgba,Image.open(ART/"courier-front.png").convert("RGBA").tobytes())
        side=stream.load(0,1,0)
        self.assertEqual(stream.sample(0,36+12,20),side.texel(12,20))
        self.assertIs(stream.load(0,0,0),first)
        stream.load(0,2,0)
        self.assertEqual(stream.stats()["resident_lru"],[[0,0,0],[0,2,0]])
        self.assertEqual(stream.stats()["resident_bytes"],2*size)
        self.assertEqual(stream.stats()["evictions"],1)
        self.assertEqual(stream.stats()["verified_loads"],3)
        self.assertEqual(side.rgba,Image.open(ART/"courier-side.png").convert("RGBA").tobytes())

    def test_coarse_fallback_resolves_an_actual_supplied_page(self):
        # 72x72 virtual base; existing 36x36 sheet is the entire mip-1 page.
        page=record(ART/"courier-side.png",1,0,0,"fixtures/workshop/courier-side.png")
        t=TextureStream(ROOT,manifest([page],width=72,height=72,levels=2),36*36*4)
        with self.assertRaises(Fault) as ex:
            t.sample(0,23,35)
        self.assertEqual(ex.exception.data["code"],"MR_RENDER3D_TEXTURE_MISSING")
        expected=Image.open(ART/"courier-side.png").convert("RGBA").getpixel((11,17))
        self.assertEqual(t.sample(0,23,35,fallback=True),expected)
        self.assertEqual(t.stats()["fallbacks"],1)
        self.assertEqual(t.dimensions(1),(36,36))

    def test_preflight_budget_pin_and_fail_closed(self):
        good=record(ART/"courier-front.png",0,0,0,"fixtures/workshop/courier-front.png")
        bad={**record(ART/"courier-side.png",0,1,0,"fixtures/workshop/courier-side.png"),"sha256":"0"*64}
        t=TextureStream(ROOT,manifest([good,bad],width=72,height=72,levels=2),36*36*4)
        resident=t.load(0,0,0)
        with self.assertRaises(Fault) as ex:
            t.sample(0,55,26,fallback=True)
        self.assertEqual(ex.exception.data["code"],"MR_RENDER3D_TEXTURE_PIN")
        self.assertIs(t.load(0,0,0),resident)
        self.assertEqual(t.stats()["evictions"],0)
        small=TextureStream(ROOT,manifest([good]),4)
        with self.assertRaises(Fault) as ex:
            small.load(0,0,0)
        self.assertEqual(ex.exception.data["code"],"MR_RENDER3D_TEXTURE_BUDGET")
        self.assertEqual(small.stats()["verified_loads"],0)

    def test_edge_and_regular_local_file_only(self):
        with tempfile.TemporaryDirectory(prefix="mossrail-texture-stream-") as d:
            folder=Path(d)
            (folder/"page.png").write_bytes((ART/"courier-front.png").read_bytes())
            actual=folder/"page.png"
            (folder/"page-link.png").symlink_to("page.png")
            rec=record(actual,0,0,0)
            m=manifest([rec],width=36,height=36,edge=64)
            (folder/"atlas.json").write_text(json.dumps(m))
            t=TextureStream.from_manifest(folder,"atlas.json",36*36*4)
            self.assertEqual(t.load(0,0,0).width,36)
            wrong=TextureStream(folder,{**m,"width":35},36*36*4)
            with self.assertRaises(Fault) as ex:
                wrong.load(0,0,0)
            self.assertEqual(ex.exception.data["code"],"MR_RENDER3D_TEXTURE_DIMENSIONS")
            link=TextureStream(folder,manifest([{**rec,"path":"page-link.png"}],width=36,height=36),36*36*4)
            with self.assertRaises(Fault) as ex:
                link.load(0,0,0)
            self.assertEqual(ex.exception.data["code"],"MR_RENDER3D_TEXTURE_READ")
            with self.assertRaises(Fault):
                TextureStream(folder,manifest([{**rec,"path":"../page.png"}]),36*36*4)


if __name__=="__main__":
    unittest.main()
