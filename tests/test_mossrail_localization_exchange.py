#!/usr/bin/env python3
"""Verify the actual CLI round-trips localization data without interpreting cells."""
import csv
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/mossrail_localization_exchange.py"
ENGINE = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else ROOT / "build/engine"


class ExchangeTest(unittest.TestCase):
    def setUp(self):
        scope = tempfile.TemporaryDirectory(prefix="mossrail-l10n-exchange-")
        self.addCleanup(scope.cleanup)
        self.root = Path(scope.name)
        self.source = self.root / "lang.json"
        self.csv = self.root / "lang.csv"
        self.result = self.root / "roundtrip.json"
        self.catalog = {"version": 1, "fallback": "pt-BR", "locales": {
            "pt-BR": {"hello": "Oi, {name}!\r\nBoa sorte.", "=heading": "=SUM(1,2)",
                      "count": {"one": "{count} moeda", "other": "{count} moedas"}},
            "ar": {"hello": "مرحبا، {name}!", "count": {
                "zero": "صفر {count}", "two": "اثنان {count}", "other": "أخرى {count}"}},
            "ja": {},
        }, "assets": {"pt-BR": {"voice": "audio/intro pt.wav"}, "ar": {}}}
        self.source.write_text(json.dumps(self.catalog, ensure_ascii=False), encoding="utf-8")

    def cli(self, operation, source, dest, *, fallback="pt-BR", ok=True):
        result = subprocess.run([sys.executable, str(TOOL), operation, str(source), "--out", str(dest),
            *(["--fallback", fallback] if operation == "import" else [])],
            capture_output=True, timeout=10)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(result.stderr)
            self.assertEqual(json.loads(result.stdout)["bytes"], dest.stat().st_size)
        else:
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertFalse(result.stdout)
            self.assertEqual(json.loads(result.stderr)["diagnostics"][0]["code"], "MR_LOCALIZATION_EXCHANGE")

    def rows(self):
        with self.csv.open(encoding="utf-8", newline="") as source:
            return list(csv.reader(source))

    def alter(self, rows):
        out = io.StringIO(newline="")
        csv.writer(out).writerows(rows)
        self.csv.write_bytes(out.getvalue().encode("utf-8"))

    def test_actual_roundtrip_multilingual_placeholders_multiline_and_formula_safe(self):
        original = self.source.read_bytes()
        self.cli("export", self.source, self.csv)
        stable = self.csv.read_bytes()
        self.cli("export", self.source, self.root / "same.csv")
        self.assertEqual(stable, (self.root / "same.csv").read_bytes())
        rows = self.rows()
        self.assertEqual(rows[0], ["kind", "locale", "key", "form", "value"])
        self.assertTrue(all(not cell.startswith(("=", "+", "-", "@", "\t", "\r", "\n"))
                            for row in rows for cell in row))
        self.assertIn(["scalar", "pt-BR", 'j:"=heading"', "", 'j:"=SUM(1,2)"'], rows)
        self.cli("import", self.csv, self.result)
        self.assertEqual(json.loads(self.result.read_bytes()), self.catalog)
        self.assertEqual(self.source.read_bytes(), original)
        self.assertEqual(self.csv.read_bytes(), stable)
        if ENGINE.is_file():
            native = subprocess.run([str(ENGINE), "localization", "validate", str(self.result)],
                                    capture_output=True, timeout=10)
            self.assertEqual(native.returncode, 0, native.stderr)
            self.assertTrue(json.loads(native.stdout)["valid"])

    def test_empty_dictionaries_and_absent_assets_remain_distinct(self):
        source = {"version": 1, "fallback": "en", "locales": {"en": {}}}
        self.source.write_text(json.dumps(source))
        self.cli("export", self.source, self.csv)
        self.cli("import", self.csv, self.result, fallback="en")
        self.assertEqual(json.loads(self.result.read_bytes()), source)

    def test_bad_utf8_duplicate_conflicts_raw_formula_mismatch_and_existing_output(self):
        self.cli("export", self.source, self.csv)
        rows = self.rows()
        scalar = next(row for row in rows if row[:3] == ["scalar", "pt-BR", 'j:"hello"'])
        plural = ["plural", "pt-BR", 'j:"hello"', "other", 'j:"another"']
        malformed = ["scalar", "pt-BR", 'j:"new"', "", "=SUM(1,2)"]
        for batch in ([*rows, scalar], [*rows, plural], [*rows, malformed]):
            self.alter(batch)
            self.cli("import", self.csv, self.result, ok=False)
            self.assertFalse(self.result.exists())
        self.csv.write_bytes(b"\xff")
        self.cli("import", self.csv, self.result, ok=False)
        self.alter(rows)
        self.cli("import", self.csv, self.result, fallback="ar", ok=False)
        self.result.write_bytes(b"keep")
        self.cli("import", self.csv, self.result, ok=False)
        self.assertEqual(self.result.read_bytes(), b"keep")
        self.cli("export", self.source, self.source, ok=False)
        self.assertEqual(json.loads(self.source.read_bytes()), self.catalog)

    def test_row_budget_is_independent_of_byte_limit(self):
        self.cli("export", self.source, self.csv)
        rows = self.rows()
        self.alter(rows + [["scalar", "pt-BR", f'j:"fixture-{i}"', "", 'j:""'] for i in range(8192)])
        self.assertLess(self.csv.stat().st_size, 1024 * 1024)
        self.cli("import", self.csv, self.result, ok=False)
        self.assertFalse(self.result.exists())

    def test_oversized_nonregular_and_unsafe_asset_rejected(self):
        alias = self.root / "alias.json"
        alias.symlink_to(self.source)
        self.cli("export", alias, self.csv, ok=False)
        self.source.write_bytes(b" " * (1024 * 1024 + 1))
        self.cli("export", self.source, self.csv, ok=False)
        self.catalog["assets"]["ar"] = {"unsafe": "../voice.wav"}
        self.source.write_text(json.dumps(self.catalog))
        self.cli("export", self.source, self.csv, ok=False)
        self.assertFalse(self.csv.exists())


if __name__ == "__main__":
    unittest.main()
