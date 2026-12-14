"""Verify the integrated renderer, resources and camera presentation on real headless GL."""
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import unittest
from unittest.mock import patch

from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from mossrail_render3d_visibility import render_frame, render_visibility

ENV={"MESA_SHADER_CACHE_DISABLE":"true","EGL_PLATFORM":"surfaceless","LIBGL_ALWAYS_SOFTWARE":"1"}
OPAQ={"base":[.5,.3,.2],"emissive":[0,0,0],"light_dir":[0,0,1],
      "radiance":[1,1,1],"roughness":.64,"metalness":0}
P=(1,0,0,0, 0,1,0,0, 0,0,-21/19,-1, 0,0,-40/19,0)
QUAD=[[-1,-1,0],[1,-1,0],[-1,1,0],[-1,1,0],[1,-1,0],[1,1,0]]


def cli(kind,fixture,fmt=None):
    cmd=[str(ROOT/"mossrail"),"render3d",kind,"--job",f"fixtures/render3d/{fixture}.json"]
    if fmt:
        cmd.extend(("--format",fmt))
    return subprocess.check_output(cmd,cwd=ROOT,env={**os.environ,**ENV},timeout=35)


class Pipeline(unittest.TestCase):
    def test_direct_deferred_streamed_meshlets_and_texture(self):
        forward=json.loads(cli("visibility","maquette-forward"))
        deferred=json.loads(cli("visibility","maquette-deferred"))
        streamed=json.loads(cli("visibility","maquette-streamed"))
        textured=json.loads(cli("visibility","maquette-textured"))
        self.assertEqual({a["object_ids_sha256"] for a in (forward,deferred,streamed)},
                         {forward["object_ids_sha256"]})
        self.assertEqual(forward["forward"]["sha256"],deferred["deferred"]["sha256"])
        self.assertEqual(streamed["deferred"]["sha256"],deferred["deferred"]["sha256"])
        steps=streamed["mesh_stream"]["steps"]
        self.assertEqual([s["resident_bytes"] for s in steps],[129,0,129])
        self.assertEqual(steps[1]["evicted"],steps[2]["loaded"])
        self.assertEqual(streamed["meshlets"]["counts"],[4])
        self.assertEqual(textured["texture_page"]["stats"]["verified_loads"],1)
        self.assertNotEqual(deferred["deferred"]["sha256"],textured["deferred"]["sha256"])
        self.assertLess(sum(n for i,n in textured["pixels"] if i),
                        sum(n for i,n in deferred["pixels"] if i))
        self.assertGreater(sum(n for i,n in textured["pixels"] if i),0)

    def test_forward_plus_consumes_csr_in_opaque_color(self):
        grouped=json.loads(cli("visibility","maquette-clustered"))
        p=grouped["forward_plus"]
        self.assertTrue(p["compute"]["verified"])
        self.assertGreater(p["stats"]["culled_pairs"],0)
        self.assertGreater(p["stats"]["assigned_pairs"],0)
        self.assertGreater(max(grouped["forward"]["peak_rgb"]),.05)
        projection=(1,0,0,0, 0,1,0,0, 0,0,-11/9,-1, 0,0,-20/9,0)
        source={"camera":{"near":1,"far":10,"fov_y":90,"aspect":1},"grid":[4,4,4],
                "lights":[{"id":"red","position":[0,0,-2.5],"radius":1.25,"radiance":[4,0,0]}]}
        with patch.dict(os.environ,ENV):
            direct=render_visibility(QUAD,[(0,0,-3,1.5)],projection,[0,0,0],10,
                                    material=dict(OPAQ,radiance=[0,0,0]))
            clustered=render_visibility(QUAD,[(0,0,-3,1.5)],projection,[0,0,0],10,
                                       material=dict(OPAQ,radiance=[0,0,0]),forward_plus=source)
        self.assertEqual(clustered["object_ids_le"],direct["object_ids_le"])
        self.assertTrue(all(r==g==b==0 for r,g,b,_ in struct.iter_unpack("<4e",direct["rgba16f_le"])))
        rgb=list(struct.iter_unpack("<4e",clustered["rgba16f_le"]))
        self.assertGreater(max(x[0] for x in rgb),.1)
        self.assertTrue(all(x[1]==x[2]==0 for x in rgb))

    def test_same_frame_occlusion_does_not_change_the_image(self):
        scene=[(0,0,-2,1.5),(0,0,-9,1.5),(6,0,-9,1.5)]
        with patch.dict(os.environ,ENV):
            all_=render_frame(QUAD,scene,P,[0,0,0],30,[128,128],OPAQ)
            filtered=render_frame(QUAD,scene,P,[0,0,0],30,[128,128],OPAQ,occluders=[0])
        self.assertEqual(filtered["occlusion"]["culled_ids"],[1])
        self.assertEqual(filtered["visible"],[0,2])
        self.assertEqual(filtered["command"][1],2)
        self.assertEqual(all_["command"][1],3)
        self.assertEqual(filtered["object_ids_le"],all_["object_ids_le"])
        self.assertEqual(filtered["rgba16f_le"],all_["rgba16f_le"])

    def test_stereo_cli_png_is_the_recorded_color_managed_pair(self):
        meta=json.loads(cli("present","maquette-stereo"))
        png=cli("present","maquette-stereo","png")
        self.assertEqual(sha256(png).hexdigest(),meta["png_sha256"])
        self.assertFalse(meta["physical_display"])
        digests={x["rgba16f_sha256"] for x in meta["sources"].values()}
        self.assertEqual(len(digests),2)
        with Image.open(BytesIO(png)) as im:
            self.assertEqual(im.size,(240,90))
            self.assertEqual(im.info["srgb"],0)
            self.assertNotEqual(im.crop((0,0,120,90)).tobytes(),im.crop((120,0,240,90)).tobytes())

    def test_clearcoat_changes_specular_color_not_geometry(self):
        param=dict(OPAQ,base=[0,0,0],roughness=.9,radiance=[2,2,2])
        with patch.dict(os.environ,ENV):
            plain=render_visibility(QUAD,[(0,0,-3,1.5)],P,[0,0,0],20,material=param)
            coated=render_visibility(QUAD,[(0,0,-3,1.5)],P,[0,0,0],20,
                                    material=dict(param,clearcoat=[1,.3]))
        self.assertEqual(plain["object_ids_le"],coated["object_ids_le"])
        def peak(frame):
            return max(p[0] for p in struct.iter_unpack("<4e",frame["rgba16f_le"]))
        self.assertGreater(peak(coated),8*peak(plain))


if __name__=="__main__":
    unittest.main()
