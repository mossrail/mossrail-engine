"""Pinned shared fragments, exact large origins and atomic active sets."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
import mossrail_anchored_store as worlds


class AnchoredStore(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.mesh = self.root / "fragments"
        self.mesh.mkdir()
        self.manifest = self.root / "world.json"
        self.raw = json.dumps({"version": 1, "nodes": [{"id": "start"}], "boxes": [], "volumes": []}).encode()
        self.pin = hashlib.sha256(self.raw).hexdigest()
        self.origin = ["1000000000000000.000001", 0, -10]
        self.doc = {"version": 1, "global": {"weather": {"rain": False}}, "instances": [
            {"id": "first", "path": "fragments/shared.json", "origin": self.origin, "sha256": self.pin},
            {"id": "second", "path": "fragments/shared.json", "origin": [0, 0, 0], "sha256": self.pin},
            {"id": "later", "path": "fragments/later.json", "origin": [1, 2, 3], "sha256": self.pin}]}
        self.write()
        (self.mesh / "shared.json").write_bytes(self.raw)

    def write(self):
        self.manifest.write_text(json.dumps(self.doc))

    def denied(self, prefix, action):
        with self.assertRaises(Fault) as error:
            action()
        self.assertEqual(error.exception.data["code"], "MR_ANCHORED_WORLD_" + prefix)

    def test_one_open_for_shared_source_and_detached_exact_data(self):
        seen = []
        original = worlds.plain
        def watch(fd, parts, cap):
            seen.append(parts[-1])
            return original(fd, parts, cap)
        with patch.object(worlds, "plain", side_effect=watch):
            storage = worlds.WorldStore(self.manifest)
            self.assertEqual(seen, ["world.json"])
            receipt = storage.set_active(["second", "first"])
            self.assertEqual(receipt["files_opened"], 1)
            self.assertEqual(receipt["loaded"], ["first", "second"])
            active = storage.documents()
            self.assertEqual(active[0]["origin"], self.origin)
            active[0]["origin"].clear()
            active[0]["fragment"]["nodes"].clear()
            self.assertEqual(storage.documents()[0]["origin"], self.origin)
            self.assertEqual(len(storage.documents()[1]["fragment"]["nodes"]), 1)
            worldvars = storage.global_state
            worldvars["weather"]["rain"] = True
            self.assertFalse(storage.global_state["weather"]["rain"])
            self.assertEqual(storage.set_active(["second"])["files_opened"], 0)
            self.assertEqual(seen, ["world.json", "shared.json"])
        self.assertEqual(storage.manifest_sha256, hashlib.sha256(self.manifest.read_bytes()).hexdigest())

    def test_bad_activation_preserves_prior_state_and_reactivating_rechecks_pin(self):
        storage = worlds.WorldStore(self.manifest)
        storage.set_active(["first"])
        before = storage.documents()
        self.denied("PATH", lambda: storage.set_active(["second", "later"]))
        self.assertEqual(storage.documents(), before)
        storage.set_active([])
        (self.mesh / "shared.json").write_bytes(self.raw + b" ")
        self.denied("PIN", lambda: storage.set_active(["second"]))
        self.assertEqual(storage.documents(), [])

    def test_link_and_out_of_range_exact_origins(self):
        storage = worlds.WorldStore(self.manifest)
        later = self.mesh / "later.json"
        later.symlink_to(self.mesh / "shared.json")
        self.denied("PATH", lambda: storage.set_active(["later"]))
        later.unlink()
        os.link(self.mesh / "shared.json", later)
        self.denied("PATH", lambda: storage.set_active(["later"]))
        self.doc["instances"][0]["origin"] = ["10000000000000000.000000000000000001", 0, 0]
        self.write()
        self.denied("SCHEMA", lambda: worlds.WorldStore(self.manifest))


if __name__ == "__main__":
    unittest.main()
