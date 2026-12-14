import io
import json
from pathlib import Path
from struct import pack
import sys
import unittest

from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import Fault
from mossrail_render3d_present import compose,stereo
from mossrail_render3d_visibility import render_visibility


def frame(size, rows, pixels):
    return {'size':size,'rows':rows,'rgba16f_le':b''.join(pack('<4e',*p) for p in pixels)}


def profile(size,layout,**extra):
    return {'size':size,'layout':layout,'transfer':'linear','tone':'clip',
            'exposure_ev':0,'background':[0,0,0,0],**extra}


class Present(unittest.TestCase):
    def test_orientation_and_linear_alpha_composition_before_srgb(self):
        background=frame([1,2],'bottom-up',[(0,0,1,1),(1,0,0,1)])
        overlay=frame([1,1],'top-down',[(0,1,0,.5)])
        p=profile([1,2],[{'camera':'main','rect':[0,0,1,2]},{'camera':'pip','rect':[0,0,1,1]}],
                  transfer='srgb')
        result=compose({'main':background,'pip':overlay},p)
        self.assertEqual(list(result['rgba8']),[188,188,0,255,0,0,255,255])
        with Image.open(io.BytesIO(result['png'])) as image:
            self.assertEqual(image.info['srgb'],0)
            self.assertEqual(image.tobytes(),result['rgba8'])

    def test_exposure_tone_and_nonfinite_rejection(self):
        hdr=frame([1,1],'top-down',[(2,1,.5,1)])
        p=profile([1,1],[{'camera':'main','rect':[0,0,1,1]}],exposure_ev=1,tone='reinhard')
        self.assertEqual(list(compose({'main':hdr},p)['rgba8']),[204,170,128,255])
        bad=frame([1,1],'top-down',[(float('inf'),0,0,1)])
        with self.assertRaises(Fault):
            compose({'main':bad},p)
        with self.assertRaises(Fault):
            compose({'main':hdr},{**p,'layout':[{'camera':'main','rect':[-1,0,1,1]}]})

    def test_real_two_view_mesa_raster_and_presentation(self):
        j=json.loads((ROOT/'fixtures/render3d/maquette-forward.json').read_bytes())
        model=json.loads((ROOT/j['maquette']).read_bytes())['meshes'][j['mesh']]
        vertices=[model['vertices'][i] for face in model['triangles'] for i in face]
        eyes=stereo(j['camera'],j['eye'],[1,0,0],.6)
        self.assertEqual(eyes['left']['eye'],[-.3,0,0])
        self.assertEqual(eyes['right']['eye'],[.3,0,0])
        self.assertNotEqual(eyes['left']['camera'],eyes['right']['camera'])
        outputs={}
        for k,v in eyes.items():
            outputs[k]=render_visibility(vertices,j['instances'],v['camera'],v['eye'],j['max_distance'],
                                         j['size'],j['material'])
        w,h=j['size']
        p=profile([w*2,h],[{'camera':'left','rect':[0,0,w,h]},
                           {'camera':'right','rect':[w,0,w,h]}],transfer='srgb',tone='reinhard')
        final=compose(outputs,p)
        self.assertNotEqual(final['report']['sources']['left']['rgba16f_sha256'],
                            final['report']['sources']['right']['rgba16f_sha256'])
        with Image.open(io.BytesIO(final['png'])) as image:
            self.assertEqual(image.size,(w*2,h))
            self.assertNotEqual(image.crop((0,0,w,h)).tobytes(),image.crop((w,0,w*2,h)).tobytes())
            self.assertIsNotNone(image.crop((0,0,w,h)).getchannel('A').getbbox())
            self.assertIsNotNone(image.crop((w,0,w*2,h)).getchannel('A').getbbox())
        self.assertFalse(final['report']['vr_runtime'])


if __name__=='__main__':
    unittest.main()
