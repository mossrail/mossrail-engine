"""Lazy verified tile activation and rollback of failed selections."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
import mossrail_nav_tiles as tiles


class TileStore(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.mesh = self.root / "tile-data"
        self.mesh.mkdir()
        self.manifest = self.root / "world.json"
        self.raw = {name: json.dumps({"version": 1, "id": name, "regions": []}).encode()
                    for name in ["lower", "upper", "later"]}
        self.doc = {"version": 1, "tiles": [{"id": key, "path": f"tile-data/{key}.json",
                   "sha256": hashlib.sha256(raw).hexdigest()} for key, raw in self.raw.items()],
                    "links": [{"id": "ladder", "src": "lower.room", "dst": "upper.room",
                               "modes": ["walk", "air"], "cost": 7, "bidirectional": False}]}
        self.manifest.write_text(json.dumps(self.doc))
        self.write("lower")
        self.write("upper")

    def write(self, key):
        (self.mesh / (key + ".json")).write_bytes(self.raw[key])

    def denied(self, code, action):
        with self.assertRaises(Fault) as error:
            action()
        self.assertEqual(error.exception.data["code"], "MR_NAV_TILE_" + code)

    def test_open_only_active_and_retain_unchanged_tile(self):
        seen = []
        original = tiles.snapshot
        def check(root, parts, cap):
            seen.append(parts[-1])
            return original(root, parts, cap)
        with patch.object(tiles, "snapshot", side_effect=check):
            store = tiles.TileStore(self.manifest)
            self.assertEqual(seen, ["world.json"])
            initial = store.set_active(["lower"])
            self.assertEqual(initial["loaded"], ["lower"])
            receipt = store.set_active(["upper", "lower"])
            self.assertEqual(receipt["reused"], ["lower"])
            self.assertEqual(receipt["loaded"], ["upper"])
            self.assertEqual(receipt["active"], ["lower", "upper"])
            self.assertEqual(seen, ["world.json", "lower.json", "upper.json"])
            self.assertEqual(store.links()[0]["modes"], ["air", "walk"])
            docs = store.documents()
            docs[0]["regions"].append({})
            self.assertEqual(store.documents()[0]["regions"], [])
            self.assertEqual(store.set_active(["upper"])["unloaded"], ["lower"])

    def test_pin_and_missing_file_fail_atomically(self):
        store = tiles.TileStore(self.manifest)
        old = store.set_active(["lower"])
        self.denied("PATH", lambda: store.set_active(["upper", "later"]))
        self.assertEqual(store.set_active(["lower"])["generation"], old["generation"])
        (self.mesh / "later.json").write_bytes(self.raw["later"] + b" ")
        self.denied("PIN", lambda: store.set_active(["later"]))
        self.write("later")
        receipt = store.set_active(["later"])
        self.assertEqual(receipt["unloaded"], ["lower"])
        self.assertEqual(receipt["loaded"], ["later"])

    def test_untrusted_links_and_tile_references_denied(self):
        self.doc["links"][0]["src"] = "unlisted.room"
        self.manifest.write_text(json.dumps(self.doc))
        self.denied("SCHEMA", lambda: tiles.TileStore(self.manifest))
        self.doc["links"][0]["src"] = "lower.room"
        self.manifest.write_text(json.dumps(self.doc))
        store = tiles.TileStore(self.manifest)
        later = self.mesh / "later.json"
        later.symlink_to(self.mesh / "lower.json")
        self.denied("PATH", lambda: store.set_active(["later"]))
        later.unlink()
        os.link(self.mesh / "lower.json", later)
        self.denied("PATH", lambda: store.set_active(["later"]))
        self.assertEqual(store.documents(), [])


if __name__ == "__main__":
    unittest.main()
