"""The real installed C++ probe, measured cold, warm and in a distinct clean cache."""
from pathlib import Path
import json
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from mossrail_document import Fault
from mossrail_foundation_build import run

PLAN = {"schema": "mossrail.foundation-build/v1", "profile": "development", "jobs": 2}


class FoundationBuild(unittest.TestCase):
    def test_real_native_compile_reproducibility(self):
        receipt = run(ROOT, PLAN)
        self.assertTrue(receipt["ok"])
        self.assertTrue(receipt["byte_for_byte"])
        self.assertTrue(receipt["isolated_clean_cache"])
        self.assertFalse(receipt["durable_cache"])
        cold, warm, clean = (receipt["runs"][key] for key in ("cold", "warm", "clean"))
        self.assertGreater(cold["bytes"], 0)
        self.assertTrue(warm["cache_hit"])
        self.assertFalse(cold["cache_hit"])
        self.assertFalse(clean["cache_hit"])
        self.assertEqual(warm["changed"], [])
        self.assertEqual(warm["rebuilt_objects"], 0)
        self.assertEqual(cold["sha256"], clean["sha256"])
        self.assertEqual(warm["sha256"], clean["sha256"])
        self.assertTrue(all(row["duration_ms"] >= 0 for row in (cold, warm, clean)))
        self.assertNotIn("/tmp/", json.dumps(receipt))
        print(json.dumps(receipt, sort_keys=True))

    def test_only_fixed_profile_and_trusted_source(self):
        for bad in ({**PLAN, "jobs": True}, {**PLAN, "profile": "custom"},
                    {**PLAN, "target": "engine"}, {**PLAN, "command": "make"}):
            with self.assertRaises(Fault) as ex:
                run(ROOT, bad)
            self.assertEqual(ex.exception.data["code"], "MR_FOUNDATION_BUILD_PLAN")
        with tempfile.TemporaryDirectory(prefix="mossrail-foundation-deny-") as other:
            with self.assertRaises(Fault) as ex:
                run(other, PLAN)
            self.assertEqual(ex.exception.data["code"], "MR_FOUNDATION_BUILD_SCOPE")
            self.assertEqual(list(Path(other).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
