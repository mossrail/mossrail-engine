#!/usr/bin/env python3
"""Quantitative diffusion controls, using exact technical float samples."""
import math
from pathlib import Path
import struct
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))

from mossrail_document import Fault
from mossrail_render3d_subsurface import resolve


def frame(width,height,colors,ids=None,depth=None):
    data={"size":[width,height],"rows":"bottom-up",
          "rgba16f_le":b"".join(struct.pack("<4e",*c) for c in colors)}
    if ids is not None:
        data.update(object_ids_le=struct.pack(f"<{len(ids)}I",*ids),depth=depth)
    return data


def profile(**extra):
    return {"radius":1,"sigmas":[1.,.5,0.],"strength":1.,"depth_threshold":.01,**extra}


def pixels(f):
    return list(struct.iter_unpack("<4e",f["rgba16f_le"]))


class SubsurfaceTest(unittest.TestCase):
    def test_measured_gaussian_channel_dependence(self):
        colors=[(0,0,0,1),(1,1,1,1),(0,0,0,1)]
        diffuse=frame(3,1,colors)
        lit=frame(3,1,colors,[7,7,7],[.5]*3)
        answer=resolve(lit,diffuse,profile())
        taps=math.exp(-.5)
        self.assertAlmostEqual(pixels(answer)[1][0],1/(1+2*taps),places=3)
        self.assertAlmostEqual(pixels(answer)[0][0],taps/(1+taps),places=3)
        left,center,right=pixels(answer)
        self.assertEqual(left,right)
        self.assertGreater(left[0],left[1])
        self.assertEqual((left[2],center[2],right[2]),(0,1,0))
        self.assertEqual(answer["subsurface"]["changed_channels_rgb"],[3,3,0])

    def test_preserves_additive_specular_emissive_and_source_alpha(self):
        colors=[(0,0,0,.25),(1,1,0,.75),(0,0,0,1)]
        diffuse=frame(3,1,colors)
        base=frame(3,1,colors,[7,7,7],[.5]*3)
        lit_colors=[(r+2,g+3,b+4,a) for r,g,b,a in colors]
        with_highlight=frame(3,1,lit_colors,[7]*3,[.5]*3)
        low=resolve(base,diffuse,profile())
        high=resolve(with_highlight,diffuse,profile())
        for x,y in zip(pixels(low),pixels(high)):
            for channel, extra in enumerate((2,3,4)):
                self.assertAlmostEqual(y[channel]-x[channel],extra,delta=.002)
            self.assertEqual(x[3],y[3])
        self.assertEqual(high["object_ids_le"],with_highlight["object_ids_le"])
        self.assertEqual(high["depth"],with_highlight["depth"])

    def test_no_bleed_through_id_void_or_depth_step(self):
        colors=[(1,1,1,1),(0,0,0,1),(0,0,0,1),(2,2,2,1),(0,0,0,1)]
        source=frame(5,1,colors)
        lit=frame(5,1,colors,[1,0,1,2,2],[.3,1,.3,.4,.8])
        result=resolve(lit,source,profile(radius=3,sigmas=[2,2,2]))
        self.assertEqual(result["rgba16f_le"],lit["rgba16f_le"])
        self.assertEqual(result["subsurface"]["accepted_taps"],{"horizontal":0,"vertical":0})

    def test_vertical_pass_and_noops(self):
        colors=[(0,0,0,1)]*4+[(1,1,1,1)]+[(0,0,0,1)]*4
        d=frame(3,3,colors)
        f=frame(3,3,colors,[2]*9,[.3]*9)
        observed=resolve(f,d,profile())
        self.assertGreater(pixels(observed)[1][0],0)
        self.assertGreater(pixels(observed)[0][0],0)
        self.assertGreater(observed["subsurface"]["accepted_taps"]["vertical"],0)
        for p in (profile(strength=0),profile(radius=0),profile(sigmas=[0,0,0])):
            self.assertEqual(resolve(f,d,p)["rgba16f_le"],f["rgba16f_le"])

    def test_bad_inputs_are_rejected(self):
        f=frame(1,1,[(0,0,0,1)],[1],[.5])
        d=frame(1,1,[(0,0,0,1)])
        for bad in ({**d,"rows":"top-down"},{**d,"depth":[.6]},
                    frame(1,1,[(float("nan"),0,0,1)])):
            with self.assertRaises(Fault):
                resolve(f,bad,profile())
        with self.assertRaises(Fault):
            resolve(f,d,profile(depth_threshold=-.01))


if __name__=="__main__":
    unittest.main()
