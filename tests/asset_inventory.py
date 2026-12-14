#!/usr/bin/env python3
"""Exercise the standalone Mossrail asset scanner through its agent-facing CLI."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / "tools" / "asset_inventory.py"


class AssetInventory(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "project"
        self.scope = self.root / "assets"
        self.scope.mkdir(parents=True)
        self.manifest = self.root / "mossrail.assets.json"

    def run_cli(self, verb="scan", status=0, more=(), root=None):
        result = subprocess.run([sys.executable, str(CLI), verb, "--root", str(root or self.root), *more],
                                text=True, capture_output=True, timeout=5)
        self.assertEqual(result.returncode, status, result)
        self.assertEqual(result.stderr, "")
        return json.loads(result.stdout), result.stdout

    def content(self, path, data=b"fixture"):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return {
            "path": path, "sha256": hashlib.sha256(data).hexdigest(),
            "origin": "authored", "license": "MIT", "credit": "Test fixture",
        }

    def declare(self, *entries):
        self.manifest.write_text(json.dumps({"version": 1, "assets": entries}), encoding="utf-8")

    def test_deterministic_order_duplicates_skip_and_group_lookup(self):
        a = self.content("assets/Zeta.txt")
        self.content("assets/alpha/História.json")
        self.content("assets/.cache/not-asset.txt")
        self.content("assets/sensitive.pem")
        self.content("assets/secrets.json")
        self.content("assets/story.xml", b"not a duplicate")
        report, raw = self.run_cli()
        self.assertEqual(raw, self.run_cli()[1])
        self.assertEqual([x["path"] for x in report["assets"]],
                         ["assets/Zeta.txt", "assets/alpha/História.json", "assets/story.xml"])
        self.assertEqual(report["duplicates"], [{"sha256": a["sha256"], "count": 2}])
        filtered, _ = self.run_cli(more=("--sha256", a["sha256"], "--prefix", "assets/alpha", "--limit", "1"))
        self.assertEqual(filtered["pagination"]["totals"]["assets"], 1)
        self.assertEqual(filtered["assets"][0]["path"], "assets/alpha/História.json")
        paged, _ = self.run_cli(more=("--offset", "1", "--limit", "1"))
        self.assertEqual(paged["assets"], report["assets"][1:2])
        compact, _ = self.run_cli(more=("--limit", "0"))
        self.assertEqual(compact["assets"], [])
        self.assertEqual(compact["pagination"]["totals"]["assets"], 3)

    def test_provenance_is_checked_locally_and_never_resolves_source(self):
        a = self.content("assets/story.txt")
        a.update(origin="generated", source="https://example.invalid/generation/1", notes="Illustrative origin")
        self.declare(a)
        passed, _ = self.run_cli("verify")
        self.assertEqual(passed["assets"][0]["provenance"]["origin"], "generated")
        self.assertEqual(passed["diagnostics"], [])
        self.content("assets/story.txt", b"tampered")
        self.content("assets/extra.txt")
        missing = self.content("assets/missing.txt")
        (self.scope / "missing.txt").unlink()
        self.declare(a, missing)
        failed, _ = self.run_cli("verify", 1)
        self.assertTrue(failed["complete"])
        self.assertEqual({d["code"] for d in failed["diagnostics"]},
                         {"MR_ASSET_HASH", "MR_ASSET_UNDECLARED", "MR_ASSET_MISSING"})

    def test_symbolic_hard_special_file_and_case_collision_are_not_read(self):
        secret = self.root.parent / "outside.txt"
        secret.write_text("outside secret", encoding="utf-8")
        (self.scope / "outside.txt").symlink_to(secret)
        (self.scope / "outside_dir").symlink_to(self.root.parent, target_is_directory=True)
        os.link(secret, self.scope / "hard.txt")
        os.mkfifo(self.scope / "fifo.txt")
        self.content("assets/Case.txt")
        self.content("assets/case.txt")
        report, raw = self.run_cli(status=1)
        self.assertFalse(report["complete"])
        self.assertEqual(report["assets"], [])
        self.assertNotIn("outside secret", raw)
        self.assertNotIn(hashlib.sha256(secret.read_bytes()).hexdigest(), raw)
        self.assertEqual({d["code"] for d in report["diagnostics"]},
                         {"MR_ASSET_NOT_PLAIN_FILE", "MR_ASSET_COLLISION"})
        alias = self.root.parent / "alias"
        alias.symlink_to(self.root, target_is_directory=True)
        denied, _ = self.run_cli(status=2, root=alias)
        self.assertEqual(denied["error"]["code"], "MR_ASSET_ROOT")

    def test_manifest_rejects_escape_and_invalid_source(self):
        a = self.content("assets/example.txt")
        for mutation in (
            {"path": "../example.txt"}, {"path": "docs/example.txt"},
            {"origin": "generated"}, {"sha256": "NOT A DIGEST"}, {"unknown": "field"},
        ):
            with self.subTest(mutation=mutation):
                self.declare({**a, **mutation})
                self.run_cli("verify", 2)
        self.manifest.write_text('{"version": 1, "assets": [], "assets": []}', encoding="utf-8")
        self.run_cli("verify", 2)
        self.manifest.unlink()
        self.manifest.symlink_to(self.scope / "example.txt")
        self.run_cli("verify", 2)

    def test_bounds_and_format_signature(self):
        self.content("assets/wrong.png", b"this is not a PNG")
        self.content("assets/text.txt", b"abc")
        bad, _ = self.run_cli(status=1)
        self.assertEqual(bad["diagnostics"][0]["code"], "MR_ASSET_SIGNATURE")
        for flag, limit in (("--max-entries", "1"), ("--max-total-bytes", "1")):
            limited, _ = self.run_cli(status=2, more=(flag, limit))
            self.assertEqual(limited["error"]["code"], "MR_ASSET_LIMIT")
            self.assertNotIn("assets", limited)
        limited, _ = self.run_cli(status=1, more=("--max-file-bytes", "3"))
        self.assertEqual(limited["diagnostics"][0]["code"], "MR_ASSET_FILE_LIMIT")
        self.assertEqual(limited["counts"]["bytes_read"], 3)


if __name__ == "__main__":
    unittest.main()
