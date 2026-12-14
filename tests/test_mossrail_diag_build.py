"""Real benign compiler output and performance threshold boundaries."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_diag_build import convert
from mossrail_document import Fault

COMPILER = shutil.which("g++") or shutil.which("clang++")


class BuildDiagnostics(unittest.TestCase):
    @unittest.skipUnless(COMPILER, "requires local GCC or Clang")
    def test_actual_compiler(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "check.cpp"
            source.write_text("int main() { return missing_identifier; }\n", encoding="ascii")
            run = subprocess.run([COMPILER, "-fsyntax-only", "-fdiagnostics-color=never", "check.cpp"],
                                 cwd=tmp, env={"PATH": os.defpath, "LC_ALL": "C"},
                                 text=True, capture_output=True, timeout=15)
            self.assertNotEqual(run.returncode, 0)
            report = convert("compilation", run.stderr)
            primary = next(row for row in report if row["severity"] == "error")
            self.assertEqual(primary["code"], "MR_DIAG_COMPILE")
            self.assertEqual(primary["location"]["path"], "check.cpp")
            self.assertEqual(primary["location"]["line"], 1)
            self.assertEqual(primary["cause"], "unresolved_identifier")
            self.assertNotIn("missing_identifier", json.dumps(report))
            self.assertFalse(list(Path(tmp).glob("*.o")))

    def test_source_paths_and_raw_message_filtered(self):
        text = ("/tmp/local/settings.cpp:3:4: error: private path marker\n"
                "src/build.cpp:7:9: warning: expected value\n"
                "../outside.cc:1:1: note: external marker")
        records = convert("compilation", text)
        self.assertEqual([row["severity"] for row in records], ["error", "warning", "info"])
        self.assertNotIn("location", records[0])
        self.assertNotIn("location", records[2])
        self.assertEqual(records[1]["location"], {"path": "src/build.cpp", "line": 7, "column": 9})
        report = json.dumps(records)
        self.assertNotIn("marker", report)
        self.assertNotIn("/tmp", report)

    def test_upper_and_lower_measured_limits(self):
        for value, limit, unit, level in ((42, 40, "ms", "warning"), (40, 40, "ms", "info"),
                                          (54, 60, "fps", "warning"), (61, 60, "fps", "info")):
            [result] = convert("performance", json.dumps({"metric": "native.render", "value": value,
                                                          "limit": limit, "unit": unit}))
            self.assertEqual(result["severity"], level)
            self.assertIn(str(value), result["message"])
            self.assertIn("minimum" if unit == "fps" else "maximum", result["message"])

    def test_invalid_observations_are_not_accepted(self):
        for domain, text in (("compilation", "no compiler observation"),
                             ("performance", '{"metric":"latency","value":NaN,"limit":10,"unit":"ms"}'),
                             ("performance", '{"metric":"latency","value":true,"limit":10,"unit":"ms"}'),
                             ("performance", '{"metric":"latency","value":12,"limit":10,"unit":"hr"}')):
            with self.assertRaises(Fault) as caught:
                convert(domain, text)
            self.assertEqual(caught.exception.data["code"], "MR_DIAGNOSTICS_SCHEMA")


if __name__ == "__main__":
    unittest.main()
