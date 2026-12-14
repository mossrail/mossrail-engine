"""Real Mesa compute dispatch, indirect drawing and object ID readback."""
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import struct
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_render3d_visibility import render_visibility
from mossrail_render3d_graph import Pass, compile_schedule, execute

TRI = [(-.2,-.2,0),(.2,-.2,0),(0,.2,0)]
IDENTITY = (1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1)
PERSPECTIVE = (1,0,0,0, 0,1,0,0, 0,0,-11/9,-1, 0,0,-20/9,0)


def draw(instances, camera=IDENTITY, distance=5, size=(64,64), material=None, mode="forward"):
    with patch.dict(os.environ, {"EGL_PLATFORM":"surfaceless","LIBGL_ALWAYS_SOFTWARE":"1",
                                 "MESA_SHADER_CACHE_DISABLE":"true"}):
        return render_visibility(TRI, instances, camera, (0,0,0), distance, size, material, mode)


def pixels(result):
    return [i for i, in struct.iter_unpack("<I", result["object_ids_le"])]


class Visibility(unittest.TestCase):
    def test_indirect_instancing_pixels_and_depth(self):
        out = draw([(0,0,-.2,.3),(4,0,0,.3),(.55,0,.2,.3),(0,0,.2,.3)])
        self.assertEqual(out["visible"], [0,2,3])
        self.assertEqual(out["command"], [3,3,0,0])
        counts = Counter(pixels(out))
        self.assertGreater(counts[1], 60)
        self.assertGreater(counts[3], 60)
        self.assertNotIn(4, counts)  # the far surface cannot overwrite the nearer one
        self.assertEqual(pixels(out)[32*64+32],1)

    def test_perspective_side_near_far_and_camera_distance(self):
        candidates = [(0,0,-3,.3),(0,0,2,.3),(0,0,-.3,.3),(6,0,-3,.3),
                      (0,0,-9,.3),(0,0,-11,.3),(0,0,-1.15,.3)]
        out = draw(candidates,PERSPECTIVE)
        self.assertEqual(out["visible"],[0,6])
        self.assertEqual(set(pixels(out)),{0,7})
        self.assertEqual(draw(candidates,PERSPECTIVE,20)["visible"],[0,4,6])

    def test_multiple_workgroups_order_matches_independent_box_oracle(self):
        rng = random.Random(9181)
        candidates = [(*(rng.uniform(-3,3) for _ in range(3)),.3) for _ in range(513)]
        want = [i for i,(x,y,z,r) in enumerate(candidates)
                if max(abs(x),abs(y),abs(z))<=1+r and x*x+y*y+z*z<=(1+r)**2]
        self.assertGreater(len(want),5)
        actual = draw(candidates,distance=1)
        self.assertEqual(actual["visible"],want)
        self.assertEqual(actual["command"],[3,len(want),0,0])
        another = draw(candidates,distance=1)
        self.assertEqual(another["object_ids_le"],actual["object_ids_le"])

    def test_empty_draw_and_all_culled(self):
        for scene in ([],[(9,9,9,.3)]):
            out = draw(scene,size=(7,5))
            self.assertEqual(out["command"],[3,0,0,0])
            self.assertEqual(out["visible"],[])
            self.assertEqual(pixels(out),[0]*35)

    def test_public_cli_reads_existing_maquette_without_writing(self):
        root = Path(__file__).resolve().parents[1]
        fixture = "fixtures/render3d/maquette-visibility.json"
        maquette = root/"fixtures/workshop/scene-space-maquette.json"
        before = maquette.read_bytes()
        env = dict(os.environ, MESA_SHADER_CACHE_DISABLE="true", LIBGL_ALWAYS_SOFTWARE="1")
        command = [str(root/"mossrail"),"render3d","visibility","--job",fixture]
        data = subprocess.check_output(command,cwd=root,env=env,timeout=20)
        self.assertEqual(subprocess.check_output(command,cwd=root,env=env,timeout=20),data)
        out = json.loads(data)
        self.assertEqual(out["command"],[12,2,0,0])
        self.assertEqual(out["visible"],[0,1])
        self.assertEqual({i for i,n in out["pixels"]},{0,1,2})
        self.assertEqual(sum(n for i,n in out["pixels"]),120*90)
        self.assertEqual(out["job_sha256"],sha256((root/fixture).read_bytes()).hexdigest())
        self.assertEqual(out["maquette_sha256"],sha256(before).hexdigest())
        self.assertEqual(maquette.read_bytes(),before)
        self.assertEqual([p["barrier"] for p in out["passes"]],[0,0x2000,0x2040,0x0200])

    def test_opaque_forward_hdr_and_integer_target_share_rasterization(self):
        spec = {"base":[.5,.2,.1],"emissive":[2,.25,.5],"light_dir":[0,0,1],
                "radiance":[0,0,0],"roughness":.5,"metalness":0}
        scene = [(0,0,-3,.3)]
        direct = draw(scene,PERSPECTIVE)
        emission = draw(scene,PERSPECTIVE,material=spec)
        self.assertEqual(emission["object_ids_le"],direct["object_ids_le"])
        colors = list(struct.iter_unpack("<4e", emission["rgba16f_le"]))
        self.assertEqual(set(colors),{(0,0,0,0),(2,.25,.5,1)})
        lit = draw(scene,PERSPECTIVE,material=dict(spec,radiance=[4,4,4],emissive=[0,0,0]))
        dark = draw(scene,PERSPECTIVE,material=dict(spec,radiance=[4,4,4],
                    emissive=[0,0,0],light_dir=[0,0,-1]))
        metal = draw(scene,PERSPECTIVE,material=dict(spec,radiance=[4,4,4],emissive=[0,0,0],metalness=1))
        key = 32*64+32
        diffuse_rgb = list(struct.iter_unpack("<4e",lit["rgba16f_le"]))[key]
        self.assertGreater(diffuse_rgb[0],diffuse_rgb[1])
        self.assertEqual(list(struct.iter_unpack("<4e",dark["rgba16f_le"]))[key],(0,0,0,1))
        self.assertGreater(list(struct.iter_unpack("<4e",metal["rgba16f_le"]))[key][0],diffuse_rgb[0])
        with self.assertRaises(Fault):
            draw(scene,PERSPECTIVE,material=dict(spec,roughness=.001))

    def test_deferred_samples_gbuffer_and_matches_forward_visibility_and_lighting(self):
        spec = {"base":[.4,.3,.2],"emissive":[1.25,0,.12],"light_dir":[.1,-.2,1],
                "radiance":[3,2,1],"roughness":.6,"metalness":.35}
        scene = [(0,0,-2,.3),(.3,0,-3,.3),(4,0,-2,.3)]
        forward = draw(scene,PERSPECTIVE,material=spec)
        deferred = draw(scene,PERSPECTIVE,material=spec,mode="deferred")
        self.assertEqual(forward["object_ids_le"],deferred["object_ids_le"])
        self.assertEqual(forward["visible"],deferred["visible"])
        self.assertEqual([a["name"] for a in deferred["passes"]],
                         ["visibility","compact","draw","lighting","inspect"])
        self.assertEqual(set(pixels(deferred)),{0,1,2})
        for a,b in zip(struct.iter_unpack("<4e",forward["rgba16f_le"]),
                       struct.iter_unpack("<4e",deferred["rgba16f_le"])):
            self.assertEqual(a,b)
        empty = draw([],PERSPECTIVE,material=spec,mode="deferred")
        self.assertEqual(set(struct.iter_unpack("<4e",empty["rgba16f_le"])),{(0,0,0,0)})
        with self.assertRaises(Fault):
            draw(scene,PERSPECTIVE,mode="deferred")

    def test_render_graph_prunes_unused_pass_and_validates_real_dependencies(self):
        def passes():
            return (
                Pass("dead", (), (("unused","ordered"),)),
                Pass("finish", (("cmd","indirect"),("visible","shader")), (("frame","ordered"),)),
                Pass("start", (("mesh","vertex"),), (("cmd","shader"),("visible","shader"))),
            )
        plan = compile_schedule(passes(),("mesh",),("frame",))
        self.assertEqual(plan,(("start",0),("finish",0x2040)))
        trace = []
        execute(plan,{"start":lambda:trace.append("start"),"finish":lambda:trace.append("finish")},
                lambda b:trace.append(b))
        self.assertEqual(trace,["start",0x2040,"finish"])
        for bad,outputs in (
            (passes(),("missing",)),
            ((Pass("p", (("a","shader"),), (("a","shader"),)),),("a",)),
            ((Pass("p", (), (("a","shader"),)),Pass("q",(),(("a","ordered"),))),("a",)),
            ((Pass("p", (("b","shader"),), (("a","shader"),)),),("a",)),
            ((Pass("p", (("mesh","bad"),), (("a","shader"),)),),("a",)),
        ):
            with self.assertRaises(Fault) as caught:
                compile_schedule(bad,("mesh",),outputs)
            self.assertEqual(caught.exception.data["code"],"MR_RENDER3D_GRAPH")

    def test_bad_inputs_get_a_structured_failure_before_egl(self):
        for scene,camera,distance,size in (
            ([(0,0,0,.01)],IDENTITY,5,(2,2)),
            ([(0,0,float("nan"),.3)],IDENTITY,5,(2,2)),
            ([(0,0,0,.3)],(0,)*16,5,(2,2)),
            ([(0,0,0,.3)],IDENTITY,-1,(2,2)),
            ([(0,0,0,.3)],IDENTITY,5,(1025,2)),
        ):
            with self.assertRaises(Fault) as ctx:
                draw(scene,camera,distance,size)
            self.assertEqual(ctx.exception.data["code"],"MR_RENDER3D_VISIBILITY")


if __name__ == "__main__":
    unittest.main()
