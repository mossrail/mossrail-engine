"""Sparse authoritative edits, exact restore pins and transactional rejection."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_region_state import Journal, checksum

SHA = "a" * 64


class RegionState(unittest.TestCase):
    def denied(self, code, call):
        with self.assertRaises(Fault) as error:
            call()
        self.assertEqual(error.exception.data["code"], "MR_REGION_STATE_" + code)

    def test_absolute_edits_merge_and_restore_exactly(self):
        journal = Journal(SHA)
        empty = journal.dump()
        self.assertEqual(journal.get(1, 2), {})
        journal.apply([{"x": 1, "z": 2, "height": 8}, {"x": -1, "z": 2, "material": "rock"}])
        final = journal.apply([{"x": 1, "z": 2, "height": -3, "material": "grass"}])
        self.assertNotEqual(final["revision"], empty["revision"])
        self.assertEqual(final["patches"], [{"x": -1, "z": 2, "material": "rock"},
                                           {"x": 1, "z": 2, "height": -3, "material": "grass"}])
        restored = Journal(SHA, final)
        self.assertEqual(restored.dump(), final)
        report = journal.get(1, 2)
        report["height"] = 0
        final["patches"][1]["height"] = 1
        self.assertEqual(restored.get(1, 2), {"height": -3, "material": "grass"})
        self.assertEqual(journal.get(1, 2), restored.get(1, 2))

    def test_failed_edit_has_no_partial_effect(self):
        journal = Journal(SHA)
        baseline = journal.apply([{"x": 1, "z": 2, "height": 4}])
        self.denied("SCHEMA", lambda: journal.apply([{"x": 1, "z": 2, "height": 5},
                                                   {"x": 2, "z": 2, "height": False}]))
        self.denied("SCHEMA", lambda: journal.apply([{"x": 2, "z": 2, "height": 4},
                                                   {"x": 2, "z": 2, "material": "rock"}]))
        self.denied("LIMIT", lambda: journal.apply([{"x": x, "z": 0, "height": 4} for x in range(1024)]))
        self.assertEqual(journal.dump(), baseline)

    def test_tamper_canonical_order_and_base_denied(self):
        journal = Journal(SHA)
        latest = journal.apply([{"x": 1, "z": 2, "height": 4}, {"x": 0, "z": 0, "height": 0}])
        self.denied("BASE", lambda: Journal("b" * 64, latest))
        bogus = deepcopy(latest)
        bogus["patches"][0]["height"] = 13
        self.denied("CHECKSUM", lambda: Journal(SHA, bogus))
        wrong_order = {**latest, "patches": list(reversed(latest["patches"]))}
        wrong_order["revision"] = checksum({key: value for key, value in wrong_order.items() if key != "revision"})
        self.denied("SCHEMA", lambda: Journal(SHA, wrong_order))


if __name__ == "__main__":
    unittest.main()
