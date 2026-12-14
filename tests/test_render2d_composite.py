"""Numeric RGBA compositing checks; no generated or modified artwork."""
from fractions import Fraction
import math
from pathlib import Path
import sys
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from mossrail_document import Fault
from mossrail_render2d_composite import composite


def oracle(dst, src, mode, mask=255):
    f = Fraction
    s = f(src[3]*mask, 255**2)
    d = f(dst[3], 255)
    a = s + d - s*d
    if not s or not d and 255*a < f(1, 2):
        return dst
    result = []
    for first, second in zip(src[:3], dst[:3]):
        c, b = f(first, 255), f(second, 255)
        blend = {'normal': c, 'add': min(1, c+b), 'multiply': c*b, 'screen': c+b-c*b}[mode]
        color = ((1-d)*s*c + (1-s)*d*b + s*d*blend) / a
        result.append(math.floor(255*color + f(1, 2)))
    return (*result, math.floor(255*a + f(1, 2)))


class Composite(unittest.TestCase):
    def test_four_modes_match_independent_exact_straight_alpha_oracle(self):
        pairs = [
            ((20, 100, 230, 255), (180, 40, 90, 255)),
            ((20, 100, 230, 123), (180, 40, 90, 67)),
            ((20, 100, 230, 0), (180, 40, 90, 137)),
            ((20, 100, 230, 0), (180, 40, 90, 0)),
        ]
        for mode in ('normal', 'add', 'multiply', 'screen'):
            for dst, src in pairs:
                for coverage in (0, 1, 127, 255):
                    with self.subTest(mode=mode, dst=dst, src=src, coverage=coverage):
                        dest = Image.new('RGBA', (1, 1), dst)
                        actual = composite(dest, Image.new('RGBA', (1, 1), src), 0, 0, mode=mode,
                                           mask=Image.new('L', (1, 1), coverage))
                        self.assertIs(actual, dest)
                        self.assertEqual(dest.getpixel((0, 0)), oracle(dst, src, mode, coverage))

    def test_clip_and_rgba_mask_use_unshifted_sprite_coordinates(self):
        dest = Image.new('RGBA', (3, 2), (0, 0, 0, 0))
        src = Image.new('RGBA', (3, 2), (200, 0, 0, 255))
        src.putpixel((1, 0), (17, 31, 77, 128))
        mask = Image.new('RGBA', (3, 2), (0, 0, 0, 0))
        mask.putpixel((1, 0), (255, 255, 255, 127))
        mask.putpixel((2, 0), (10, 200, 13, 255))
        composite(dest, src, -1, 0, clip=[0, 0, 1, 1], mask=mask)
        self.assertEqual(dest.getpixel((0, 0)), (17, 31, 77, 64))
        for xy in ((1, 0), (2, 0), (0, 1), (1, 1), (2, 1)):
            self.assertEqual(dest.getpixel(xy), (0, 0, 0, 0))

    def test_overlapping_self_copy_does_not_feed_back_into_source(self):
        image = Image.new('RGBA', (4, 1))
        image.putdata([(a, 0, 0, 255) for a in (1, 2, 3, 4)])
        composite(image, image, 1, 0)
        self.assertEqual([image.getpixel((x, 0))[0] for x in range(4)], [1, 1, 2, 3])
        original = image.tobytes()
        composite(image, image, 500, 0, clip=(0, 0, 0, 1))
        self.assertEqual(image.tobytes(), original)

    def test_invalid_public_arguments_reject_before_mutating(self):
        dest = Image.new('RGBA', (1, 1), (7, 8, 9, 10))
        src = Image.new('RGBA', (1, 1), (20, 30, 40, 50))
        for options in ({'mode': 'unknown'}, {'clip': [0, 0, -1, 1]},
                        {'mask': Image.new('L', (2, 1))}):
            with self.assertRaises(Fault) as error:
                composite(dest, src, 0, 0, **options)
            self.assertEqual(error.exception.data['code'], 'MR_RENDER2D_COMPOSITE')
            self.assertEqual(dest.getpixel((0, 0)), (7, 8, 9, 10))


if __name__ == '__main__':
    unittest.main()
