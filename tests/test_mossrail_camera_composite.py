#!/usr/bin/env python3
"""Pixel-level checks for real RGB composition of deterministic index fixtures."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_camera_composite import HEIGHT, PIXELS, WIDTH, compose
from mossrail_document import Fault


COLORS = [(7, 15, 25), (220, 5, 10), (1, 190, 35), (30, 48, 245)]
FRAMES = {
    "left": (b"\x01" * 160 + b"\x02" * 160) * HEIGHT,
    "right": b"\x03" * PIXELS,
}


def win(channel, x=0, y=0, w=WIDTH, h=HEIGHT):
    return {"channel": channel, "x": x, "y": y, "w": w, "h": h}


class CompositeTest(unittest.TestCase):
    def test_native_split_canvas_and_nearest_no_new_colors(self):
        image = compose(FRAMES, COLORS, [win("left", w=160), win("right", x=160, w=160)])
        self.assertEqual(image.mode, "RGB")
        self.assertEqual(image.size, (320, 180))
        self.assertEqual(image.getpixel((79, 60)), COLORS[1])
        self.assertEqual(image.getpixel((80, 60)), COLORS[2])
        self.assertEqual(image.getpixel((159, 60)), COLORS[2])
        self.assertEqual(image.getpixel((160, 60)), COLORS[3])
        raw = image.tobytes()
        self.assertEqual(set(zip(raw[0::3], raw[1::3], raw[2::3])), set(COLORS[1:]))

    def test_pip_order_and_background_without_drawing_new_media(self):
        corners = [win("left"), win("right", 240, 8, 72, 45)]
        image = compose(FRAMES, COLORS, corners)
        self.assertEqual(image.getpixel((240, 8)), COLORS[3])
        self.assertEqual(image.getpixel((311, 52)), COLORS[3])
        self.assertEqual(image.getpixel((312, 52)), COLORS[2])
        self.assertEqual(compose(FRAMES, COLORS, corners[::-1]).getpixel((240, 8)), COLORS[2])
        thumbnail = compose({0: FRAMES["left"]}, COLORS, [win(0, 3, 4, 2, 1)])
        self.assertEqual(thumbnail.getpixel((3, 4)), COLORS[1])
        self.assertEqual(thumbnail.getpixel((4, 4)), COLORS[2])
        self.assertEqual(thumbnail.getpixel((5, 4)), (0, 0, 0))

    def test_native_max_palette_slots_and_unmodified_inputs(self):
        palette = [(i, (i + 7) % 256, (i + 19) % 256) for i in range(256)]
        raw = bytes([255]) * PIXELS
        rendered = compose({"a": raw}, palette, [win("a")])
        self.assertEqual(rendered.getpixel((319, 179)), palette[-1])
        self.assertEqual(raw, bytes([255]) * PIXELS)
        self.assertEqual(palette[1], (1, 8, 20))

    def test_invalid_channels_pixels_palette_and_geometry(self):
        cases = (
            (FRAMES, COLORS, [win("missing")]),
            (FRAMES, COLORS, []),
            (FRAMES, COLORS, [win("left", x=True)]),
            (FRAMES, COLORS, [win("left", y=179, h=2)]),
            (FRAMES, COLORS, [win("left", w=0)]),
            (FRAMES, COLORS, [win("left")] * 17),
            ({**FRAMES, "invalid": bytes(PIXELS - 1)}, COLORS, [win("left")]),
            ({"a": bytes([4]) * PIXELS}, COLORS, [win("a")]),
            (FRAMES, [[0, 0, 0, 255]], [win("left")]),
            (FRAMES, [[300, 0, 0]], [win("left")]),
        )
        for arguments in cases:
            with self.assertRaises(Fault) as denied:
                compose(*arguments)
            self.assertEqual(denied.exception.data["code"], "MR_CAMERA_LAYOUT")


if __name__ == "__main__":
    unittest.main()
