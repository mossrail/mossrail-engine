#!/usr/bin/env python3
"""Use native-resolution control pixels and a branch-selected SRT timeline."""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
from mossrail_cinematic_post import captions, finish_frame
from mossrail_cinematic_timeline import schedule
from mossrail_document import Fault


POST = {"exposure_pct": 100, "letterbox_px": 0, "focus_rect": None, "blur_radius": 0}


class CinemaPost(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="mossrail-cinematic-post-")
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.raw = self.dir/"in.png"
        with Image.new("RGBA", (128,80), (100,50,25,255)) as img:
            for x in range(0,128,2):
                img.paste((180,80,40,255), (x,12,x+1,46))
            img.save(self.raw)
        self.before = self.raw.read_bytes()
        self.output = self.dir/"post.png"

    def test_exposure_focus_bars_and_fade_native_pixels(self):
        info = finish_frame(self.raw,self.output,{**POST, "exposure_pct":50,"letterbox_px":4,
                                                 "focus_rect":[30,20,58,20], "blur_radius":3},fade=.2)
        png = self.output.read_bytes()
        self.assertEqual((info["width"],info["height"],info["bytes"],info["sha256"]),
                         (128,80,len(png),hashlib.sha256(png).hexdigest()))
        with Image.open(self.output) as frame:
            self.assertEqual(frame.size,(128,80))
            self.assertEqual(frame.getpixel((32,24)), (72,32,16,255))
            self.assertEqual(frame.getpixel((33,24)), (40,20,10,255))
            outside_light = frame.getpixel((20,24))[0]
            self.assertGreater(outside_light,40)
            self.assertLess(outside_light,72)
            self.assertEqual(frame.getpixel((20,3)), (0,0,0,255))
            self.assertEqual(frame.getpixel((20,76)), (0,0,0,255))
        self.assertFalse(info["caption_applied"])
        self.assertEqual(self.raw.read_bytes(),self.before)

    def test_subtitle_pixels_stay_visible_over_fade(self):
        info = finish_frame(self.raw,self.output,POST,{"speaker":"Guarda","text":"Saída!"},fade=1)
        with Image.open(self.output) as img:
            self.assertEqual(img.getpixel((0,0)), (0,0,0,255))
            bright = [(x,y) for y in range(img.height) for x in range(img.width)
                      if img.getpixel((x,y))[0] > 100]
            self.assertTrue(bright)
            self.assertTrue(all(0 < x < 128 and 40 < y < 80 for x,y in bright))
        self.assertTrue(info["caption_applied"])

    def test_exact_srt_skips_unselected_branch(self):
        shots = {
            "start": {"duration_ms": 700, "next": None, "choices": {"safe":"safe","detour":"unused"},
                      "subtitles": [{"from_ms": 20, "to_ms": 640, "text": "Saída", "speaker":"Guarda"}]},
            "safe": {"duration_ms": 500, "next": None, "choices": {},
                     "subtitles": [{"from_ms": 200, "to_ms": 300,"text":"Caminho seguro"}]},
            "unused": {"duration_ms": 700, "next": None, "choices": {},
                       "subtitles": [{"from_ms": 0, "to_ms": 200, "text":"Não usado"}]},
        }
        timeline = schedule(shots,"start",{"start":"safe"},10)
        projected = captions(shots,timeline,self.dir)
        self.assertEqual(projected, [
            {"shot":"start","from_ms":20,"to_ms":640,"speaker":"Guarda","text":"Saída"},
            {"shot":"safe","from_ms":900,"to_ms":1000,"text":"Caminho seguro"},
        ])
        self.assertEqual((self.dir/"subtitles.srt").read_text(),
                         "1\n00:00:00,020 --> 00:00:00,640\nGuarda: Saída\n\n"
                         "2\n00:00:00,900 --> 00:00:01,000\nCaminho seguro\n\n")

    def test_invalid_geometry_and_text_do_not_write(self):
        for post, value, fade in (({**POST,"focus_rect":[0,0,129,2]},None,0),
                                  ({**POST,"letterbox_px":60},None,0), (POST,None,float("nan")),
                                  (POST,"<i>Markup denied</i>",0), (POST,"One\n\nLater",0)):
            with self.assertRaises(Fault) as result:
                finish_frame(self.raw,self.output,post,value,fade)
            self.assertEqual(result.exception.data["code"],"MR_CINEMATIC_POST")
            self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
