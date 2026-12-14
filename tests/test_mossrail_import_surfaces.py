#!/usr/bin/env python3
"""Exercise typed import observations through the actual CLI without executing imports."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / "mossrail"
SENTINEL = b"private-fixture-copper-e8c145"
OTHER = b"private-fixture-malachite-9bf38d"


class ImportSurfacesCLI(unittest.TestCase):
    def setUp(self):
        self.workspace = Path(self.enterContext(tempfile.TemporaryDirectory(
            prefix="mossrail-typed-import-")))
        self.json_body = b'{"' + SENTINEL + b'":{"notes":"' + OTHER + b'","may_execute":true}}'
        (self.workspace / "input.json").write_bytes(self.json_body)
        (self.workspace / "literal.txt").write_bytes(SENTINEL + b"\n")
        (self.workspace / "invalid.json").write_bytes(b'{"' + SENTINEL + b'":')
        (self.workspace / "duplicate.json").write_bytes(
            b'{"' + SENTINEL + b'":1,"' + SENTINEL + b'":2}')

    def snapshot(self):
        return {p.relative_to(self.workspace).as_posix():
                ("file", p.read_bytes()) if p.is_file() else ("directory", None)
                for p in self.workspace.rglob("*")}

    def call(self, *args):
        before = self.snapshot()
        result = subprocess.run([CLI, "--workspace", self.workspace, "context", *args],
                                capture_output=True, timeout=10)
        self.assertEqual(self.snapshot(), before)
        for marker in (SENTINEL, OTHER):
            self.assertNotIn(marker, result.stdout + result.stderr)
        return result

    def audit(self, *operations):
        (self.workspace / "plan.json").write_text(json.dumps({
            "schema":"mossrail.context-plan/v1", "operations":operations
        }), encoding="utf-8")
        return self.call("gather", "--plan", "plan.json")

    def observation(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, b"")
        return json.loads(result.stdout)["results"][0]

    def deny(self, result, code):
        self.assertEqual(result.returncode, 2, result)
        self.assertEqual(result.stdout, b"")
        self.assertIn(code, result.stderr)

    def test_literal_catalog_is_independent_of_workspace_contents(self):
        first = self.call("import-surfaces")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(first.stderr, b"")
        (self.workspace / "input.json").write_bytes(b"[]")
        second = self.call("import-surfaces")
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(second.stdout, first.stdout)
        self.assertEqual(second.stderr, b"")
        data = json.loads(first.stdout)
        self.assertEqual(data["schema"], "mossrail.import-surfaces/v1")
        self.assertEqual(data["scope"], "source-inventory-not-global-certification")
        surfaces = {row["id"]:row for row in data["surfaces"]}
        self.assertEqual(len(surfaces), len(data["surfaces"]))
        self.assertIn("editor-scene", surfaces)
        self.assertIn("native-project-manifest", surfaces)
        self.assertEqual(surfaces["context-import-audit"]["execution"], "none")
        self.assertEqual(surfaces["context-import-audit"]["authority"], "none")

    def test_json_is_observed_without_exposing_keys_values_or_authority(self):
        result = self.audit({"op":"import-audit", "path":"input.json", "kind":"json"})
        item = self.observation(result)
        self.assertEqual(item, {
            "schema":"mossrail.typed-import-boundary/v1", "kind":"json",
            "trust":"untrusted-project-data", "authority":"none", "execution":"none",
            "sha256":hashlib.sha256(self.json_body).hexdigest(), "bytes":len(self.json_body),
            "summary":{"root_type":"object", "container_depth":2, "values":4},
            "path":"input.json", "op":"import-audit",
        })

    def test_web_package_is_only_a_format_observation(self):
        raw = b"<!doctype html><html><head><title>" + SENTINEL + b"</title></head></html>"
        (self.workspace / "preview.html").write_bytes(raw)
        item = self.observation(self.audit({
            "op":"import-audit", "path":"preview.html", "kind":"web-package",
        }))
        self.assertEqual(item, {
            "schema":"mossrail.typed-import-boundary/v1", "kind":"web-package",
            "trust":"untrusted-project-data", "authority":"none", "execution":"none",
            "sha256":hashlib.sha256(raw).hexdigest(), "bytes":len(raw),
            "summary":{"container":"utf8-html", "validation":"format-marker-only"},
            "path":"preview.html", "op":"import-audit",
        })

    def test_invalid_kind_mismatch_and_json_denied_without_partial_output(self):
        valid = {"op":"import-audit", "path":"input.json", "kind":"json"}
        for path, kind in (("input.json", "invented"), ("input.json", None), ("literal.txt", "json"),
                           ("invalid.json", "json"), ("duplicate.json", "json")):
            with self.subTest(path=path, kind=kind):
                self.deny(self.audit(valid, {"op":"import-audit", "path":path, "kind":kind}),
                          b"MR_CONTEXT_IMPORT")

    def test_legacy_audit_preserves_exact_text_envelope_and_rejects_json(self):
        raw = (self.workspace / "literal.txt").read_bytes()
        item = self.observation(self.audit({"op":"import-audit", "path":"literal.txt"}))
        self.assertEqual(item, {
            "schema":"mossrail.import-boundary/v1", "trust":"untrusted-project-data",
            "may_authorize":False, "may_execute":False, "sha256":hashlib.sha256(raw).hexdigest(),
            "bytes":len(raw), "line_count":1, "cue_counts":{}, "locations":[],
            "op":"import-audit", "path":"literal.txt",
        })
        self.deny(self.audit({"op":"import-audit", "path":"input.json"}), b"MR_CONTEXT_IMPORT")


if __name__ == "__main__":
    unittest.main()
