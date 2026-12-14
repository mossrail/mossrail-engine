#!/usr/bin/env python3
"""Verify deterministic diagnostic grouping and compact baseline comparison."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
from mossrail_diag_baseline import compare, group, snapshot
from mossrail_document import Fault


def diag(code="MR_TEST", **kwargs):
    return {"code": code, "domain": "compilation", "severity": "warning", "message": "bounded diagnostics",
            "suggested_actions": ["Inspect the local line."], "documentation": "docs/diagnostics.md",
            "id": "local-sample", **kwargs}


class Baseline(unittest.TestCase):
    def denied(self, fn, *args):
        with self.assertRaises(Fault) as exc:
            fn(*args)
        self.assertEqual(exc.exception.data["code"], "MR_DIAGNOSTICS_SCHEMA")

    def test_stable_group_key_tracks_file_line_and_ignores_column_message(self):
        main = diag(location={"path": "cli/main.cpp", "line": 17, "column": 2})
        duplicate = diag(id="a", message="another literal", location={"path": "cli/main.cpp", "line": 17, "column": 7})
        rows = [main, duplicate,
                diag(location={"path": "cli/main.cpp", "line": 18}),
                diag(location={"path": "cli/part.cpp", "line": 17}),
                diag(domain="runtime", location={"path": "cli/main.cpp", "line": 17}),
                diag(severity="error", location={"path": "cli/main.cpp", "line": 17})]
        before = deepcopy(rows)
        out = group(rows)
        self.assertEqual(out, group(list(reversed(rows))))
        self.assertEqual(before, rows)
        self.assertEqual(len(out), 5)
        shared, = [item for item in out if item["count"] == 2]
        self.assertEqual(shared["location"], {"path":"cli/main.cpp","line":17})
        self.assertEqual(shared["example"], duplicate)
        self.assertEqual(group([duplicate])[0]["key"], group([main])[0]["key"])

    def test_compact_baseline_diffs_and_non_file_pointer(self):
        start = group([diag("MR_INCREASE"), diag("MR_DECREASE"), diag("MR_DECREASE"),
                       diag("MR_RESOLVED"), diag("MR_EQUAL")])
        current = group([diag("MR_INCREASE"), diag("MR_INCREASE"), diag("MR_DECREASE"),
                         diag("MR_NEW"), diag("MR_EQUAL", location={"pointer":"/settings/name"})])
        base = snapshot(start)
        self.assertEqual(set(base), {"schema", "groups"})
        self.assertEqual([row["key"] for row in base["groups"]], sorted(row["key"] for row in base["groups"]))
        self.assertTrue(all(set(row) == {"key", "count"} for row in base["groups"]))
        categorized = compare(current, base)
        for category, code, before, after in (
            ("new", "MR_NEW", 0, 1), ("increased", "MR_INCREASE", 1, 2),
            ("resolved", "MR_RESOLVED", 1, 0), ("decreased", "MR_DECREASE", 2, 1),
        ):
            key = group([diag(code)])[0]["key"]
            self.assertEqual(categorized[category], [
                {"key": key, "before": before, "after": after, "delta": after-before}
            ])

    def test_bounds_and_malformed_baselines(self):
        latest = group([diag()])
        good = snapshot(latest)
        row = good["groups"][0]
        for baseline in ({}, {**good,"extra":"no"}, {**good,"groups":[row,row]},
                         {**good,"groups":[{**row,"count":0}]},
                         {**good,"groups":[{**row,"count":True}]},
                         {**good,"groups":[{**row,"count":4097}]},
                         {**good,"groups":[{**row,"text":"unexpected"}]}):
            self.denied(compare, latest, baseline)
        self.denied(group, [diag()]*4097)
        self.denied(group, [diag("MR_"+str(i)) for i in range(129)])
        self.denied(group, [diag(message="x"*8193)])
        self.denied(group, [diag(location={"path": "../out.cpp", "line": 1})])


if __name__ == "__main__":
    unittest.main()
