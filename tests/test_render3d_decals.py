import hashlib
import json
from pathlib import Path
from struct import iter_unpack, pack
import sys
import unittest
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import Fault
from mossrail_render3d_decals import compose, inverse, reconstruct
from mossrail_render3d_texture_stream import Page

IDENTITY=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1]


def project(page,**opts):
    return {'id':'decal','lo':[-1,-1,-1],'hi':[1,1,1],'axis':'z','opacity':1,'page':page,**opts}


class Decals(unittest.TestCase):
    def test_close_volume_and_background_depth_are_masked(self):
        page=Page(0,0,0,1,1,bytes([188,0,0,128]),'0'*64)
        px=pack('<4e',0,0,1,1)
        frame={'size':[3,1],'rows':'bottom-up','rgba16f_le':px*3,'depth':pack('<3f',.5,.5,1)}
        got=compose(frame,IDENTITY,[project(page,lo=[-.4,-1,-1])])
        self.assertTrue(got['frame']['rgba16f_le'].startswith(px))
        self.assertTrue(got['frame']['rgba16f_le'].endswith(px))
        selected=list(iter_unpack('<4e',got['frame']['rgba16f_le']))[1]
        self.assertAlmostEqual(selected[0],.2524,places=3)
        self.assertAlmostEqual(selected[2],.498,places=3)
        self.assertEqual(selected[3],1)
        self.assertEqual(got['report']['coverage_pixels'],1)
        self.assertEqual(got['report']['depth_or_alpha_masked_pixels'],1)
        self.assertEqual(got['frame']['depth'],frame['depth'])

    def test_world_reconstruction_and_projection_with_existing_texture(self):
        job=json.loads((ROOT/'fixtures/render3d/maquette-forward.json').read_bytes())
        m=job['camera']
        z=-5
        depth=((m[10]*z+m[14])/(m[11]*z+m[15])+1)/2
        self.assertAlmostEqual(reconstruct(inverse(m),0,0,depth)[2],z,places=12)
        src=ROOT/'fixtures/workshop/glaze.png'
        with Image.open(src) as image:
            image=image.convert('RGBA')
            page=Page(0,0,0,*image.size,image.tobytes(),hashlib.sha256(src.read_bytes()).hexdigest())
        frame={'size':[8,8],'rgba16f_le':pack('<4e',0,0,0,1)*64,'depth':[depth]*64}
        hit=compose(frame,m,[project(page,lo=[-10,-10,-5.5],hi=[10,10,-4.5])])
        miss=compose(frame,m,[project(page,lo=[-10,-10,-2.5],hi=[10,10,-1.5])])
        self.assertGreater(hit['report']['coverage_pixels'],0)
        self.assertNotEqual(hit['frame']['rgba16f_le'],frame['rgba16f_le'])
        self.assertEqual(miss['report']['coverage_pixels'],0)
        self.assertEqual(miss['frame']['rgba16f_le'],frame['rgba16f_le'])

    def test_singular_camera_and_depth_mismatch_rejected(self):
        f={'size':[1,1],'rgba16f_le':pack('<4e',0,0,0,1),'depth':[.5]}
        with self.assertRaises(Fault):
            compose(f,[0]*16,[])
        with self.assertRaises(Fault):
            compose({**f,'depth':b'x'},IDENTITY,[])


if __name__=='__main__':
    unittest.main()
