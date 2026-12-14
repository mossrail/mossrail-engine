from ctypes.util import find_library
from hashlib import sha256
import io
import os
from pathlib import Path
from struct import pack
import sys
import unittest
from unittest.mock import patch

from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import Fault
from mossrail_render3d_displays import parse_monitors,preflight,route,show_sdl


def inputs():
    return {'red':{'size':[2,1],'rows':'bottom-up','rgba16f_le':pack('<8e',1,0,0,1,1,0,0,.5)},
            'green':{'size':[2,1],'rows':'top-down','rgba16f_le':pack('<8e',0,1,0,1,0,1,0,1)}}


def prof(cam):
    return {'size':[2,1],'layout':[{'camera':cam,'rect':[0,0,2,1]}],'transfer':'srgb','tone':'clip',
            'exposure_ev':0,'background':[0,0,0,0]}


def targets():
    return [{'id':'primary','profile':prof('red'),'monitor':'eDP-1'},
            {'id':'preview','profile':prof('green'),'monitor':'DP-2'}]


class DisplayTests(unittest.TestCase):
    def test_simultaneous_logical_targets_and_no_preflight_by_default(self):
        with patch('mossrail_render3d_displays.preflight',side_effect=AssertionError('must not query')):
            r=route(inputs(),targets())
        self.assertTrue(r['report']['headless'])
        self.assertFalse(r['report']['desktop_presented'])
        self.assertEqual(r['report']['platform_preflight']['status'],'not_requested')
        for name,color in (('primary',(255,0,0,255)),('preview',(0,255,0,255))):
            with Image.open(io.BytesIO(r['targets'][name]['png'])) as image:
                self.assertEqual(image.getpixel((0,0)),color)
        with self.assertRaises(Fault):
            route(inputs(),targets()+targets())

    def test_preflight_without_local_display_and_real_format_parsing(self):
        listing=(b'Monitors: 2\n 0: +*eDP-1 1920/309x1080/174+0+0 eDP-1\n'
                 b' 1: +DP-2 1280/200x720/100-1280+30 DP-2\n')
        monitors=parse_monitors(listing)
        self.assertEqual(monitors[1]['geometry'],[-1280,30,1280,720])
        self.assertTrue(monitors[0]['primary'])
        with patch.dict(os.environ,{'DISPLAY':'remote.invalid:0'}):
            self.assertEqual(preflight()['reason'],'no_local_x_display')
        with patch.dict(os.environ,{'DISPLAY':''}):
            actual=route(inputs(),targets(),desktop=True)['report']
        self.assertEqual([e['preflight'] for e in actual['targets']],['unavailable','unavailable'])
        # Unit-level mapping test; does not claim monitors in this environment.
        with patch('mossrail_render3d_displays.preflight',return_value={
                'provider':'xrandr','status':'available','monitors':monitors[:1]}):
            mocked=route(inputs(),targets(),desktop=True)['report']
        self.assertEqual([e['preflight'] for e in mocked['targets']],['matched','not_found'])
        self.assertFalse(mocked['physical_display_verified'])

    @unittest.skipUnless(find_library('SDL2-2.0'),'SDL2 library unavailable')
    def test_actual_two_sdl_software_windows_on_dummy_display(self):
        r=route(inputs(),targets())
        shown=show_sdl(r,{'primary':0,'preview':0},0,test_dummy=True)
        self.assertEqual(shown['driver'],'dummy')
        self.assertFalse(shown['physical_display_verified'])
        expected=[bytes([255,0,0,255,128,0,0,255]),bytes([0,255,0,255])*2]
        self.assertEqual([row['verified_rgba8_sha256'] for row in shown['windows']],
                         [sha256(data).hexdigest() for data in expected])
        with self.assertRaises(Fault):
            show_sdl(r,{'primary':0,'preview':1},0,test_dummy=True)
        with self.assertRaises(Fault):
            show_sdl(r,{'primary':0},0,test_dummy=True)


if __name__=='__main__':
    unittest.main()
