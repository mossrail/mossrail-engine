#!/usr/bin/env python3
"""Optical equations and actual Mesa RGBA/forward-depth witnesses."""
import json
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))

from mossrail_document import Fault, Workspace
from mossrail_render3d_optical import compose
from mossrail_render3d_visibility import frame_job


def frame(w,h,colors,depth):
    return {"size":[w,h],"rows":"bottom-up","rgba16f_le":b"".join(struct.pack("<4e",*c) for c in colors),
            "depth":depth}


def layer(f,kind="blend",**material):
    return {"frame":f,"material":{"kind":kind,**material}}


def rgba(f):
    return list(struct.iter_unpack("<4e",f["rgba16f_le"]))


class OpticalTest(unittest.TestCase):
    def test_depth_sort_straight_alpha_and_opaque_tie(self):
        base=frame(3,1,[(0,0,1,1)]*3,[.8,.3,.4])
        front=frame(3,1,[(1,0,0,.5)]*3,[.2,.4,.4])
        farther=frame(3,1,[(0,1,0,.5)]*3,[.6,.5,.6])
        out=compose(base,[layer(front),layer(farther)])
        self.assertEqual(rgba(out),[(.5,.25,.25,1),(0,0,1,1),(0,0,1,1)])
        self.assertEqual(out["optical"]["occluded_fragments"],4)
        self.assertEqual(out["depth"],base["depth"])
        self.assertEqual(out["rgba16f_le"],compose(base,[layer(farther),layer(front)])["rgba16f_le"])

    def test_transmission_tint_and_no_background_opacity(self):
        base=frame(2,1,[(1,.5,.25,1),(0,0,0,0)],[.8,1])
        glass=frame(2,1,[(.5,1,1,1)]*2,[.5,.5])
        result=compose(base,[layer(glass,"glass",ior=1,tint=[.5,1,1])])
        self.assertEqual(rgba(result),[(.5,.5,.25,1),(0,0,0,0)])
        reflection=compose(base,[layer(glass,"glass",ior=1.5,transmission=0)])
        self.assertEqual(rgba(reflection),[(.5,1,1,1)]*2)

    def test_refraction_uses_only_deeper_source(self):
        green=(0,1,0,1)
        black=(0,0,0,1)
        base=frame(5,1,[black,green,black,black,black],[.9]*5)
        overlay=frame(5,1,[black]*5,[1,1,1,.5,1])
        mat=layer(overlay,"water",ior=1.5,normal=[.6,0,.8],refraction_px=8)
        out=compose(base,[mat])
        self.assertGreater(rgba(out)[3][1],.9)
        self.assertEqual(out["optical"]["refraction_samples"],1)
        base["depth"][1]=.4
        out=compose(base,[mat])
        self.assertEqual(rgba(out)[3],black)
        self.assertEqual(out["optical"]["refraction_fallbacks"],1)

    def test_fail_closed_limits(self):
        f=frame(1,1,[(0,0,0,1)],[.5])
        with self.assertRaises(Fault):
            compose(f,[layer(f,"glass",normal=[0,0,0])])
        with self.assertRaises(Fault):
            compose({**f,"depth":[float("nan")]},[])
        with self.assertRaises(Fault):
            compose(f,[layer({**f,"rows":"top-down"})])
        with self.assertRaises(Fault):
            compose(frame(1,1,[(float("inf"),0,0,1)],[.5]),[])

    def test_real_native_readback_layers_occlude_and_transmit(self):
        recipe=json.loads((ROOT/"fixtures/render3d/maquette-forward.json").read_bytes())
        front={**recipe,"instances":[[0,0,-3.7,2]],"material":{**recipe["material"],"emissive":[0,1,0]}}
        opaque={**recipe,"instances":[[0,0,-4.8,2]]}
        back={**recipe,"instances":[[0,0,-6.0,2]],"material":{**recipe["material"],"emissive":[0,0,2]}}
        with Workspace(ROOT,ROOT/"build/engine",read_only=True) as ws:
            f,a,b=(frame_job(ws,j,read_depth=True)[0] for j in (front,opaque,back))
        out=compose(a,[layer(f,"water",alpha=.5,ior=1.333,normal=[.4,0,.9],refraction_px=12),layer(b,alpha=.6)])
        self.assertGreater(out["optical"]["fragments"],0)
        self.assertGreater(out["optical"]["occluded_fragments"],0)
        self.assertGreater(out["optical"]["refraction_samples"],0)
        self.assertNotEqual(out["rgba16f_le"],a["rgba16f_le"])
        self.assertEqual(out["depth"],a["depth"])
        self.assertEqual(out["backend"],a["backend"])


if __name__=="__main__":
    unittest.main()
