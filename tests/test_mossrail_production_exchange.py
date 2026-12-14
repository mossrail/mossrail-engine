#!/usr/bin/env python3
"""Exercise deterministic offline production plan exchange and spreadsheet handling."""

import copy
import csv
import hashlib
import io
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_production_exchange import (  # noqa: E402
    ExchangeError, MAX_PLAN_BYTES, SCHEMA, export_csv, export_json, preview,
)


def plan():
    return {
        "schema": "mossrail.production/v1",
        "project": "studio",
        "roadmap": [{"id": "road", "title": "Construção", "milestones": ["mile"]}],
        "milestones": [{"id": "mile", "title": "Aceite", "target": None}],
        "tasks": [
            {"id": "review", "title": "Revisar, testar", "milestone": "mile", "status": "todo",
             "depends_on": ["base"], "requirements": [66, 10], "files": ["core/test.cpp", "docs/check.md"],
             "commits": ["a" * 40], "tests": ["test-local"], "assets": ["asset-a"], "scenes": ["scene-a"]},
            {"id": "base", "title": "Base", "milestone": "mile", "status": "done", "depends_on": [],
             "requirements": [66], "files": [], "commits": [], "tests": [], "assets": [], "scenes": []},
        ],
        "records": [{"id": "risk-a", "kind": "risk", "task": "review", "title": "Risco", "status": "open",
                     "detail": "Conferir a entrega offline.", "severity": "medium"}],
        "tests": [{"id": "test-local", "path": "tests/check.py", "status": "pending", "sha256": None}],
        "assets": [{"id": "asset-a", "path": "art/asset.png", "status": "pending", "sha256": None}],
        "scenes": [{"id": "scene-a", "path": "scenes/entry.json", "status": "pending", "sha256": None}],
        "regressions": [{"id": "reg-a", "task": "review", "test": "test-local", "title": "Falha", "status": "open"}],
    }


def hash_incoming(plan):
    # Independent statement of the wire encoding; no private implementation calls.
    canonical = json.dumps(plan, ensure_ascii=True, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


class ExchangeTest(unittest.TestCase):
    def test_export_deterministic_and_detached(self):
        sample = plan()
        reversed_keys = dict(reversed(list(sample.items())))
        a, b = export_json(sample), export_json(reversed_keys)
        self.assertEqual(a, b)
        self.assertEqual(a, {"schema": SCHEMA, "sha256": hash_incoming(sample), "plan": sample})
        a["plan"]["tasks"][0]["files"].append("untrusted/extra")
        self.assertNotIn("untrusted/extra", sample["tasks"][0]["files"])
        self.assertNotIn("untrusted/extra", b["plan"]["tasks"][0]["files"])

    def test_structural_import_preview_is_read_only(self):
        before, after = plan(), plan()
        after["tasks"][0]["status"] = "doing"
        after["tasks"].reverse()
        after["records"].clear()
        after["tests"][0]["status"] = "pass"
        after["tests"][0]["sha256"] = "b" * 64
        after["scenes"].append({"id": "scene-b", "path": "scenes/second.json", "status": "pending", "sha256": None})
        package = export_json(after)
        saved_current, saved_package = copy.deepcopy(before), copy.deepcopy(package)
        r = preview(before, package)
        self.assertFalse(r["identical"])
        self.assertEqual(r["summary"], {"added": 1, "removed": 1, "changed": 2, "reordered_sections": 1})
        self.assertEqual(r["sections"]["tasks"]["changed"], [{"id": "review", "fields": ["status"]}])
        self.assertEqual(r["sections"]["scenes"]["added"], ["scene-b"])
        self.assertEqual(r["sections"]["records"]["removed"], ["risk-a"])
        self.assertEqual(r["base_sha256"], hash_incoming(before))
        self.assertEqual(r["incoming_sha256"], hash_incoming(after))
        self.assertEqual(before, saved_current)
        self.assertEqual(package, saved_package)
        self.assertTrue(preview(before, export_json(before))["identical"])

    def test_tamper_and_project_identity(self):
        current = plan()
        envelope = export_json(current)
        envelope["plan"]["records"][0]["detail"] = "Não é o texto exportado."
        with self.assertRaises(ExchangeError) as bad:
            preview(current, envelope)
        self.assertEqual(bad.exception.code, "PRODUCTION_EXCHANGE_INTEGRITY")
        other = plan()
        other["project"] = "studio-2"
        with self.assertRaises(ExchangeError) as bad:
            preview(current, export_json(other))
        self.assertEqual(bad.exception.code, "PRODUCTION_EXCHANGE_PROJECT")
        with self.assertRaises(ExchangeError) as bad:
            preview(current, {**export_json(current), "apply": True})
        self.assertEqual(bad.exception.code, "PRODUCTION_EXCHANGE_SCHEMA")

    def test_valid_checksum_does_not_bypass_the_model(self):
        invalid = plan()
        invalid["tasks"][0]["depends_on"] = ["absent"]
        envelope = {"schema": SCHEMA, "plan": invalid, "sha256": hash_incoming(invalid)}
        with self.assertRaises(ExchangeError) as bad:
            preview(plan(), envelope)
        self.assertEqual(bad.exception.code, "MR_PROD_REFERENCE")
        with self.assertRaises(ExchangeError) as bad:
            export_json({"bad": "x" * MAX_PLAN_BYTES})
        self.assertEqual(bad.exception.code, "PRODUCTION_EXCHANGE_LIMIT")

    def test_csv_task_and_trace_fields_and_spreadsheet_formulas(self):
        sample = plan()
        # Leading whitespace/format character and formulas should remain text.
        sample["tasks"][0]["title"] = ' \u2060=1+1, "text"'
        sample["tasks"][1]["title"] = "+1+1"
        csv_text = export_csv(sample)
        self.assertEqual(csv_text, export_csv(sample))
        self.assertIn("\r\n", csv_text)
        rows = list(csv.DictReader(io.StringIO(csv_text, newline="")))
        self.assertEqual(rows[0]["task_id"], "base")
        self.assertEqual(rows[0]["title"], "'+1+1")
        self.assertEqual(rows[2]["task_id"], "review")
        self.assertEqual(rows[2]["title"], """' \u2060=1+1, "text" """.rstrip())
        links = [(r["relation_type"], r["relation_value"]) for r in rows if r["task_id"] == "review" and r["record_type"] == "trace"]
        self.assertEqual(links, [("dependency", "base"), ("requirement", "10"), ("requirement", "66"),
                                 ("file", "core/test.cpp"), ("file", "docs/check.md"), ("commit", "a"*40),
                                 ("test", "test-local"), ("asset", "asset-a"), ("scene", "scene-a")])
        self.assertEqual(export_json(sample)["plan"]["tasks"][1]["title"], "+1+1")


if __name__ == "__main__":
    unittest.main()
