#!/usr/bin/env python3
"""Local pipeline data/map normalization and structural model checks."""
import json
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_asset_data import build as data
from mossrail_asset_models import build as model
from mossrail_document import Fault


class DataModelTest(unittest.TestCase):
    def test_data_formats_normalize_identical_typed_values(self):
        value = {"food": ["manga", "banana"], "health": 50, "safe": True}
        formats = {"json": json.dumps(value).encode(), "toml": b'food=["manga","banana"]\nhealth=50\nsafe=true',
                   "yaml": b'food: [manga, banana]\nhealth: 50\nsafe: true'}
        results = [data(raw, "." + ext, {}) for ext, raw in formats.items()]
        self.assertEqual(len({item[0]["json"] for item in results}), 1)
        self.assertEqual(json.loads(results[0][0]["json"]), value)
        artifacts, meta = data(b'id,delta,text\r\none,-2,"valor, literal"\r\n', "csv", {})
        self.assertEqual(json.loads(artifacts["json"]), [{"id": "one", "delta": "-2", "text": "valor, literal"}])
        self.assertEqual(meta["rows"], 1)

    def test_tmx_and_ldtk_keep_local_map_references_as_metadata_only(self):
        tmx = (b'<?xml version="1.0" encoding="UTF-8"?>'
               b'<map orientation="orthogonal" width="2" height="3" tilewidth="16" tileheight="16">'
               b'<tileset source="sprites/absent.tsx"/><layer><data encoding="csv">1,0</data></layer></map>')
        artifacts, meta = data(tmx, "tmx", {})
        self.assertEqual(artifacts, {"tmx": tmx})
        self.assertEqual((meta["width"], meta["height"], meta["external_references_not_loaded"]), (2, 3, 1))
        self.assertEqual(meta["declared_references"], ["sprites/absent.tsx"])
        ldtk = {"jsonVersion": "1.5.3", "levels": [{"identifier": "Arena", "externalRelPath": "maps/arena.ldtkl"}],
                "defs": {}}
        artifacts, meta = data(json.dumps(ldtk).encode(), "ldtk", {})
        self.assertEqual(json.loads(artifacts["ldtk"]), ldtk)
        self.assertEqual(meta["external_references_not_loaded"], 1)
        self.assertEqual(meta["declared_references"], ["maps/arena.ldtkl"])

    def test_rejects_duplicate_keys_yaml_graph_formula_xml_declarations_and_remote_reference(self):
        bad = [
            ("json", b'{"a": 1, "a": 2}'),
            ("json", b'{"a": NaN}'),
            ("toml", b'meeting=2026-01-02'),
            ("yaml", b'value: !example 12'),
            ("yaml", b'one: &first 5\ntwo: *first'),
            ("yaml", b'a: 1\na: 2'),
            ("csv", b'a,b\n1,=example'),
            ("csv", b'a,a\n1,2'),
            ("csv", b'a,b\nonlyone'),
            ("tmx", b'<!DOCTYPE map><map orientation="orthogonal" width="1" height="1" tilewidth="1" tileheight="1"/>'),
            ("tmx", b'<map orientation="orthogonal" width="1" height="1" tilewidth="1" tileheight="1">'
                    b'<tileset source="https://example.invalid/tiles.tsx"/></map>'),
        ]
        for extension, payload in bad:
            with self.subTest(extension=extension), self.assertRaises(Fault) as refused:
                data(payload, extension, {})
            self.assertEqual(refused.exception.data["code"], "MR_ASSET_DATA")

    def test_obj_and_gltf_structural_metadata_without_resolving_references(self):
        obj = (b'mtllib unavailable.mtl\nv 0 0 0\nv 1 0 0\nv 0 1 0\n'
               b'vt 0 0\nvt 1 0\nvt 0 1\nf -3/1 -2/2 -1/3\n')
        artifacts, meta = model(obj, "obj", {})
        self.assertEqual(artifacts, {"obj": obj})
        self.assertEqual((meta["vertices"], meta["faces"], meta["external_references_not_loaded"]), (3, 1, 1))
        self.assertTrue(meta["structural_only"])
        self.assertEqual(meta["declared_references"], ["unavailable.mtl"])
        gltf = {"asset": {"version": "2.0"}, "buffers": [{"byteLength": 36, "uri": "unavailable.bin"}],
                "bufferViews": [{"buffer": 0, "byteLength": 36}],
                "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"}],
                "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
                "nodes": [{"mesh": 0}], "scenes": [{"nodes": [0]}], "scene": 0}
        raw = json.dumps(gltf).encode()
        artifacts, meta = model(raw, "gltf", {})
        self.assertEqual(artifacts, {"gltf": raw})
        self.assertEqual((meta["meshes"], meta["primitives"], meta["external_references_not_loaded"]), (1, 1, 1))
        self.assertEqual(meta["declared_references"], ["unavailable.bin"])
        gltf["buffers"][0].pop("uri")
        description = json.dumps(gltf).encode()
        description += b" " * (-len(description) % 4)
        buff = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0)
        chunks = struct.pack("<II", len(description), 0x4E4F534A) + description
        chunks += struct.pack("<II", len(buff), 0x004E4942) + buff
        blob = struct.pack("<4sII", b"glTF", 2, len(chunks) + 12) + chunks
        glb, glb_meta = model(blob, "glb", {})
        self.assertEqual(glb, {"glb": blob})
        self.assertEqual(glb_meta["declared_references"], [])
        for payload, ext in ((blob[:-1], "glb"), (b"v 0 0 0\nf 1 2 3", "obj"),
                             (b"v 0 0 0\nmtllib ../alien.mtl", "obj"),
                             (b'{"asset":{"version":"2.0"},"nodes":[{"children":[0]}]}', "gltf"),
                             (b'{"asset":{"version":"2.0"},"buffers":[{"byteLength":1,"uri":"https://example.invalid/a"}]}', "gltf")):
            with self.assertRaises(Fault) as refused:
                model(payload, ext, {})
            self.assertEqual(refused.exception.data["code"], "MR_ASSET_MODEL")


if __name__ == "__main__":
    unittest.main()
