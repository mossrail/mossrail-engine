#!/usr/bin/env python3
"""Verify manual observations remain bounded display metadata."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_monitor_observations import KINDS, STATUSES, validate


BASE = {"kind": "files", "operation": "scene.inspect", "subject": "cenas/clareira.json",
        "status": "observed", "detail": "Nós conferidos; sem alterações."}


class ObservationTest(unittest.TestCase):
    def reject(self, body):
        with self.assertRaises(Fault) as denied:
            validate(body)
        self.assertEqual(denied.exception.data["code"], "MR_MONITOR_SCHEMA")
        return denied.exception.data

    def test_all_declared_kinds_and_statuses_valid_as_display(self):
        for kind in KINDS:
            for status in STATUSES:
                event = {**BASE, "kind": kind, "status": status}
                copy = validate(event)
                self.assertEqual(copy, event)
                self.assertIsNot(copy, event)
        self.assertEqual(validate({**BASE, "detail": ""})["detail"], "")

    def test_lifecycle_and_nested_or_executable_fields_cannot_be_marked(self):
        for kind in ("created", "started", "finished", "cancel_requested", "cancelled", "failed"):
            self.reject({**BASE, "kind": kind})
        for key in ("payload", "token", "arguments", "credential", "command", "approval"):
            self.reject({**BASE, key: "synthetic"})
        for operation in ("", "scene.inspect path", "file;option", "z" * 65):
            self.reject({**BASE, "operation": operation})
        self.reject({**BASE, "status": "finished"})
        self.reject({**BASE, "subject": {"path": "file"}})

    def test_printable_utf8_byte_bounds(self):
        self.assertEqual(validate({**BASE, "subject": "é" * 128})["subject"], "é" * 128)
        self.assertEqual(validate({**BASE, "detail": "é" * 256})["detail"], "é" * 256)
        for value in ("é" * 257, "\n", "\x00", "\ud800", "\u202e", "   ", True):
            self.reject({**BASE, "detail": value})
        self.reject({**BASE, "subject": ""})
        self.reject({**BASE, "subject": "é" * 129})

    def test_obvious_credential_markers_never_echoed(self):
        marker = "dummy-fixture-credential"
        for detail in (f'password={marker}', f'"api_key": "{marker}"',
                       f'Authorization: Bearer {marker}', f'refresh_token={marker}',
                       f'-----BEGIN PRIVATE KEY----- {marker}'):
            self.assertNotIn(marker, str(self.reject({**BASE, "detail": detail})))
            self.assertNotIn(marker, str(self.reject({**BASE, "subject": detail})))


if __name__ == "__main__":
    unittest.main()
