"""Flat layered OpenRaster proof with exact PNG preservation and safe import."""
from io import BytesIO
from pathlib import Path
import stat
import sys
import unittest
import zipfile

from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_art_ora import MIMETYPE, pack, unpack
from mossrail_document import Fault


def png(size, color):
    out = BytesIO()
    Image.new("RGBA", size, color).save(out, format="PNG")
    return out.getvalue()


def rewrite(raw, change_xml=lambda b: b, unexpected=None):
    out = BytesIO()
    with zipfile.ZipFile(BytesIO(raw)) as before, zipfile.ZipFile(out, "w") as after:
        for row in before.infolist():
            part = before.read(row)
            after.writestr(row, change_xml(part) if row.filename == "stack.xml" else part)
        if unexpected:
            after.writestr(*unexpected)
    return out.getvalue()


class OpenRaster(unittest.TestCase):
    def setUp(self):
        self.layers = [{"name": "Destaque", "x": -1, "y": 1, "png": png((2, 1), (255, 0, 0, 128))},
                       {"name": "Fundo", "x": 0, "y": 0, "png": png((2, 2), (0, 0, 255, 255))}]
        self.raw = pack(3, 2, self.layers)

    def denied(self, code, raw):
        with self.assertRaises(Fault) as error:
            unpack(raw)
        self.assertEqual(error.exception.data["code"], "MR_ART_ORA_" + code)

    def test_top_to_bottom_rgba_layer_bytes_and_actual_merge(self):
        self.assertEqual(self.raw, pack(3, 2, self.layers))
        self.assertEqual(unpack(self.raw), {"width": 3, "height": 2, "layers": self.layers})
        with zipfile.ZipFile(BytesIO(self.raw)) as archive:
            first = archive.infolist()[0]
            self.assertEqual((first.filename, first.compress_type, archive.read(first)),
                             ("mimetype", zipfile.ZIP_STORED, MIMETYPE))
            with Image.open(BytesIO(archive.read("mergedimage.png"))) as image:
                self.assertEqual(image.size, (3, 2))
                self.assertEqual(image.getpixel((0, 1)), (128, 0, 127, 255))
                self.assertEqual(image.getpixel((1, 1)), (0, 0, 255, 255))
                self.assertEqual(image.getpixel((2, 1)), (0, 0, 0, 0))

    def test_xml_permissions_and_unsupported_compositing(self):
        self.denied("XML", rewrite(self.raw, lambda b: b.replace(b"<image ", b"<!DOCTYPE image><image ")))
        self.denied("SCHEMA", rewrite(self.raw, lambda b: b.replace(b'opacity="1.0"', b'opacity="0.5"')))
        self.denied("SCHEMA", rewrite(self.raw, lambda b: b.replace(b'visibility="visible"', b'visibility="hidden"')))
        self.denied("ZIP", rewrite(self.raw, lambda b: b.replace(b"data/layer000.png", b"../escaped.png")))

    def test_unsafe_or_unreferenced_zip_members(self):
        self.denied("ZIP", rewrite(self.raw, unexpected=("../escaped.png", b"sample")))
        self.denied("ZIP", rewrite(self.raw, unexpected=("data/extra.png", self.layers[0]["png"])))
        entry = zipfile.ZipInfo("data/link.png")
        entry.create_system = 3
        entry.external_attr = (stat.S_IFLNK | 0o777) << 16
        self.denied("ZIP", rewrite(self.raw, unexpected=(entry, b"data/layer000.png")))


if __name__ == "__main__":
    unittest.main()
