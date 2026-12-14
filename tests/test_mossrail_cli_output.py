"""Stable batch format, safe diagnostic rendering, and deterministic paging."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_cli_output import render, select_rows
from mossrail_document import Fault

REPORT = {"schema": "mossrail.cli-batch-report/v1", "plan_sha256": "d" * 64,
          "ok": False, "status": "failed", "dry_run": True, "apply": False,
          "steps": [{"id": "inspect", "method": "scene.inspect", "status": "ok",
                     "result": {"count": 4}},
                    {"id": "validate", "method": "scene.validate", "status": "error",
                     "diagnostic": {"code": "MR_SAMPLE", "severity": "error",
                                    "message": "See /home/work/private.json\u0001.",
                                    "location": {"path": "rooms/main.json", "line": 3, "column": 1}}}],
          "diagnostic": None}


class Output(unittest.TestCase):
    def test_json_and_jsonl(self):
        doc = json.loads(render(REPORT))
        self.assertEqual(doc["steps"][0]["result"], {"count": 4})
        self.assertEqual(doc["steps"][1]["diagnostic"]["location"]["path"], "rooms/main.json")
        self.assertNotIn(b"/home/work", render(REPORT))
        rows = [json.loads(line) for line in render(REPORT, "jsonl").splitlines()]
        self.assertEqual([row["type"] for row in rows], ["header", "step", "step", "summary"])
        self.assertEqual(rows[-1]["summary"], {"steps": 2, "succeeded": 1, "failed": 1})
        self.assertEqual(rows[2]["step"], doc["steps"][1])

    def test_quiet_and_verbose(self):
        quiet = json.loads(render(REPORT, quiet=True))
        self.assertNotIn("steps", quiet)
        self.assertEqual(quiet["summary"]["failed"], 1)
        self.assertEqual(len(render(REPORT, "jsonl", quiet=True).splitlines()), 2)
        self.assertNotIn(b"validate", render(REPORT, "text", quiet=True))
        self.assertNotIn(b"MR_SAMPLE", render(REPORT, "text"))
        self.assertIn(b"MR_SAMPLE", render(REPORT, "text", verbose=True))
        self.assertIn(b"failed", render(REPORT, "text", quiet=True))

    def test_limit_and_pagination(self):
        rows = [{"name": "Vila Norte", "n": 1}, {"name": "Vila Sul", "n": 2}, {"name": "Campo", "n": 3}]
        self.assertEqual(select_rows(rows, ["name"], "VILA", 1),
                         {"rows": [{"name": "Vila Norte"}], "total": 2, "next_offset": 1})
        self.assertEqual(select_rows(rows, ["n"], "vila", 1, 1),
                         {"rows": [{"n": 2}], "total": 2, "next_offset": None})
        with self.assertRaises(Fault):
            render(REPORT, quiet=True, verbose=True)
        huge = {**REPORT, "steps": [{"result": ["x" * 100_000] * 30}]}
        with self.assertRaises(Fault) as error:
            render(huge)
        self.assertEqual(error.exception.data["code"], "MR_CLI_OUTPUT")


if __name__ == "__main__":
    unittest.main()
