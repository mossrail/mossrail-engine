"""Analytical and actual Mesa checks for optional world-space surface lobes."""

import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_document import Fault
from mossrail_render3d_material_lobes import GLSL, lobe

N = (0.,0.,1.)
T, B = (1.,0.,0.), (0.,1.,0.)
A = (.6,.35,.15)
L = (.6,0.,.8)
H = (.6,0.,1.8)


class Lobes(unittest.TestCase):
    def test_anisotropic_rotation_and_isotropic_limit(self):
        x = lobe(1,A,N,N,L,H,T,.55,.2,.8)
        y = lobe(1,A,N,N,L,H,B,.55,.2,.8)
        self.assertGreater(x[0], 2*y[0])
        self.assertEqual(y,lobe(1,A,N,N,L,H,T,.55,.2,-.8))
        at_pole = lobe(1,A,N,N,N,N,T,.5)
        analytical = .04/(4*math.pi*(.5**4))
        for c in at_pole:
            self.assertAlmostEqual(c,analytical)
        self.assertEqual(at_pole,lobe(1,A,N,N,N,N,(0.,0.,0.),.5))
        self.assertEqual(lobe(0,A,N,N,L,H,T,.5),[0.,0.,0.])

    def test_fiber_cloth_and_skin_directional_behavior(self):
        hair = lobe(2,A,N,N,N,N,T,.45)
        self.assertGreater(hair[0],lobe(2,A,N,N,L,H,T,.45)[0])
        self.assertAlmostEqual(hair[0],lobe(2,A,N,N,L,H,B,.45)[0])
        self.assertEqual(lobe(3,A,N,N,N,N,T,.55),[0.,0.,0.])
        grazing = (math.sqrt(.99),0.,.1)
        self.assertGreater(lobe(3,A,N,grazing,grazing,grazing,T,.55)[0],0.)
        white = (1.,1.,1.)
        pole = lobe(4,white,N,N,N,N,T,.5)
        edge = lobe(4,white,N,N,grazing,N,T,.5)
        self.assertGreater(edge[0],edge[2])
        self.assertLess(pole[0],pole[2])
        self.assertEqual(lobe(4,white,N,N,(0.,0.,-1.),N,T,.5),[0.,0.,0.])
        n = 3000
        for i in range(3):
            integral = 0.
            for k in range(n):
                mu = (k+.5)/n
                angle = (math.sqrt(1-mu*mu),0.,mu)
                integral += 2*math.pi * mu * lobe(4,white,N,N,angle,N,T,.5)[i] / n
            self.assertAlmostEqual(integral,1.,places=7)

    def test_actual_mesa_shader_matches_reference(self):
        from mossrail_shader_preview import render
        vertex = """#version 430 core
        void main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2); gl_Position=vec4(p*2.0-1.0,0.0,1.0);}
        """
        for mode in (0,1,2,3,4):
            fragment = "#version 430 core\n" + GLSL.decode("ascii") + f"""
            out vec4 pixel;
            void main(){{
                vec3 f=mr_material_lobe({mode},vec3(.6,.35,.15),vec3(0.,0.,1.),
                    vec3(0.,0.,1.),vec3(.6,0.,.8),vec3(.6,0.,1.8),
                    vec3(1.,0.,0.),.55,.2,.7);
                pixel=vec4(f/(1.+f),1.);
            }}
            """
            try:
                result = render({"vertex":vertex,"fragment":fragment},
                                "desktop",[1.,1.,1.,1.],[255,255,255,255])
            except Fault as exc:
                if exc.data["code"] in ("MR_SHADER_COMPUTE_BACKEND","MR_SHADER_COMPUTE_CONTEXT"):
                    self.skipTest("Optional local software Mesa EGL unavailable")
                raise
            want = [round(255*x/(1+x)) for x in lobe(mode,A,N,N,L,H,T,.55,.2,.7)]+[255]
            self.assertTrue(all(abs(a-b)<=1 for a,b in zip(result["rgba"],want)),
                            (mode,result["rgba"],want))


if __name__ == "__main__":
    unittest.main()
