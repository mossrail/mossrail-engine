"""Deterministic private cache and fail-closed artifact verification."""
from concurrent.futures import ThreadPoolExecutor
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
import mossrail_asset_cache as subject

KEY = "a" * 64
RESULT = {"artifacts": {".text": b"sample\x00"}, "meta": {"w": 9, "sources": ["local"]}}


class CacheTest(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.parent = Path(sandbox.name)
        self.root = self.parent / "cache"

    def denied(self, code, action):
        with self.assertRaises(Fault) as error:
            action()
        self.assertEqual(error.exception.data["code"], "MR_ASSET_CACHE_" + code)

    def test_repeat_reuses_exact_bytes_and_conflict_preserves_entry(self):
        with subject.Cache(self.root) as cache:
            self.assertIsNone(cache.get(KEY))
            self.assertIs(cache.put(KEY, RESULT), True)
            entry = self.root / (KEY + ".json")
            saved = entry.read_bytes()
            self.assertEqual(entry.stat().st_mode & 0o777, 0o600)
            self.assertIs(cache.put(KEY, RESULT), False)
            self.assertEqual(cache.get(KEY), RESULT)
            self.denied("CONFLICT", lambda: cache.put(KEY, {**RESULT, "meta": {}}))
            self.assertEqual(entry.read_bytes(), saved)
        self.assertEqual(self.root.stat().st_mode & 0o777, 0o700)

    def test_inner_checksum_even_when_outer_is_recomputed(self):
        with subject.Cache(self.root) as cache:
            cache.put(KEY, RESULT)
            entry = self.root / (KEY + ".json")
            doc = json.loads(entry.read_bytes())
            doc["artifacts"][".text"]["data"] = "bmV3"
            doc.pop("sha256")
            body = json.dumps(doc, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode()
            doc["sha256"] = hashlib.sha256(body).hexdigest()
            entry.write_text(json.dumps(doc))
            self.denied("CORRUPT", lambda: cache.get(KEY))
            self.denied("CORRUPT", lambda: cache.put(KEY, RESULT))

    def test_short_limit_and_link_rejection(self):
        with subject.Cache(self.root) as cache:
            with patch.object(subject, "MAX_DECODED", 2):
                self.denied("LIMIT", lambda: cache.put(KEY, RESULT))
            self.assertIsNone(cache.get(KEY))
            outside = self.parent / "outside"
            outside.write_bytes(b"external")
            entry = self.root / (KEY + ".json")
            entry.symlink_to(outside)
            self.denied("CORRUPT", lambda: cache.get(KEY))
            entry.unlink()
            os.link(outside, entry)
            self.denied("CORRUPT", lambda: cache.get(KEY))
            self.assertEqual(outside.read_bytes(), b"external")
        alias = self.parent / "alias"
        alias.symlink_to(self.root)
        self.denied("PATH", lambda: subject.Cache(alias).__enter__())

    def test_concurrent_publishes_allow_exactly_one_install(self):
        def write(i):
            with subject.Cache(self.root) as cache:
                installed = cache.put(KEY, RESULT)
                self.assertEqual(cache.get(KEY), RESULT)
                return installed
        with ThreadPoolExecutor(max_workers=6) as workers:
            self.assertEqual(sum(workers.map(write, range(12))), 1)


if __name__ == "__main__":
    unittest.main()
