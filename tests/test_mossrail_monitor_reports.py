#!/usr/bin/env python3
"""Machine and text monitor views over one source journal."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_monitor_reports import status, text
from mossrail_monitor_store import append, create, read


def observation(kind="approvals", status="applied", detail="Relato de revisão"):
    return {"kind":kind,"operation":"scene.apply","subject":"rooms/sample.json",
            "status":status,"detail":detail}


class MonitorReports(unittest.TestCase):
    def test_actual_store_records_share_one_status_and_observation_projection(self):
        with tempfile.TemporaryDirectory(prefix="mossrail-monitor-reports-") as work:
            root = Path(work)
            b = create(root, ".monitor", "second", "editor")
            create(root, ".monitor", "first", "editor")
            append(root, ".monitor", "first", {"kind":"started"})
            append(root, ".monitor", "first", observation())
            records = read(root, ".monitor")
        report = status(list(reversed(records)))
        expected = hashlib.sha256(json.dumps(records, ensure_ascii=True, sort_keys=True,
                                   separators=(",", ":")).encode("ascii")).hexdigest()
        self.assertEqual(report["source_sha256"], expected)
        self.assertEqual(report, status(records))
        self.assertEqual(report["counts"], {
            "agents":1, "sessions":2, "events":4, "states":{"ready":1,"running":1},
            "event_counts":{"created":2,"started":1,"approvals":1},
        })
        first, second = report["sessions"]
        self.assertEqual(second["session"], b["session"])
        self.assertEqual(first["state"], "running")
        self.assertEqual(first["history"], [{"index":0,"kind":"created"},{"index":1,"kind":"started"}])
        self.assertEqual(first["events"][-1], observation())
        dashboard = text(report)
        self.assertIn("first | agente editor | estado running", dashboard)
        self.assertIn("relato approvals (applied) | scene.apply | rooms/sample.json: Relato de revisão",
                      dashboard)
        self.assertIn(report["source_sha256"], dashboard)

    def test_truncation_does_not_change_totals_or_content_digest(self):
        record = {"session":"one", "agent":"editor", "events":[{"kind":"created"},
                  *(observation("logs", "observed", f"note {i}") for i in range(70))]}
        before = deepcopy(record)
        clipped = status([record])
        full = status([record], full=True)
        row = clipped["sessions"][0]
        self.assertEqual(record, before)
        self.assertEqual((row["event_total"], row["events_truncated"], len(row["events"])), (71,7,64))
        self.assertEqual(row["events"], record["events"][7:])
        self.assertEqual(row["event_counts"], {"created":1,"logs":70})
        self.assertEqual(full["sessions"][0]["events"], record["events"])
        self.assertEqual(full["source_sha256"], clipped["source_sha256"])
        record["events"][1]["detail"] = "changed hidden note"
        new = status([record])
        self.assertEqual(new["sessions"], clipped["sessions"])
        self.assertNotEqual(new["source_sha256"], clipped["source_sha256"])
        self.assertIn("7 evento(s) anterior(es) omitido(s)", text(clipped))

    def test_empty_dashboard_returns_an_observation_free_snapshot(self):
        report = status([])
        self.assertEqual(report["sessions"], [])
        self.assertEqual(report["counts"]["events"], 0)
        self.assertIn("0 agente(s), 0 sessão(ões)", text(report))


if __name__ == "__main__":
    unittest.main()
