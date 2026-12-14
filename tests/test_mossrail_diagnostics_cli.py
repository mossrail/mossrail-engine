"""Exercise the diagnostics CLI with genuine, benign local failure evidence."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else ROOT / "build/engine"
DEMO = ROOT / "demos/portable/ronda-neon/project.json"
SCHEMA = "mossrail.diagnostics-input/v1"


def digest(data):
    return hashlib.sha256(data).hexdigest()


class DiagnosticsCLI(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.manifest = self.root / "manifest.json"
        self.entries = []

    def observe(self, identity, domain, data):
        file = self.root / (identity + ".txt")
        file.write_bytes(data)
        self.entries.append(dict(id=identity, domain=domain, path=file.name, sha256=digest(data)))
        return file

    def failing(self, *argv):
        proc = subprocess.run(argv, cwd=self.root, stdin=subprocess.DEVNULL, capture_output=True, timeout=25,
                              env={**os.environ, "LC_ALL": "C"})
        self.assertNotEqual(proc.returncode, 0)
        self.assertTrue(proc.stderr)
        return proc.stderr

    def write_manifest(self, baseline=None):
        self.manifest.write_text(json.dumps(dict(schema=SCHEMA, observations=self.entries, baseline=baseline)))

    def files(self):
        return {p.relative_to(self.root).as_posix(): digest(p.read_bytes())
                for p in self.root.rglob("*") if p.is_file()}

    def report(self, *, clean=False, code=0):
        saved = self.files()
        flags = ["--require-clean"] if clean else []
        proc = subprocess.run([ROOT / "mossrail", "--workspace", self.root,
                               "diagnostics", "report", "--manifest", self.manifest.name, *flags],
                              cwd=self.root, stdin=subprocess.DEVNULL, capture_output=True, timeout=25)
        self.assertEqual(saved, self.files(), "Diagnostics reporting must stay read-only")
        self.assertEqual(code, proc.returncode, (proc.stdout, proc.stderr))
        return json.loads(proc.stdout or proc.stderr)

    def perf(self, identity, value):
        return self.observe(identity, "performance", json.dumps(
            {"metric": "build", "value": value, "limit": 100, "unit": "ms"}).encode())

    def test_real_compilation_runtime_and_python_errors_are_normalized(self):
        compiler = shutil.which("g++")
        self.assertIsNotNone(compiler, "g++ is required for the real compiler regression")
        (self.root / "syntax.cpp").write_text("int main() { return ; }\n")
        self.observe("compiler", "compilation", self.failing(
            compiler, "-std=c++20", "-fsyntax-only", "-fdiagnostics-color=never", "syntax.cpp"))
        self.observe("engine", "runtime", self.failing(
            ENGINE, "--project", DEMO, "--headless", "1", "--visual-frame", "0", "--frames", "1"))
        (self.root / "failure.py").write_text(
            "def check():\n    raise ValueError('details-only-in-raw-traceback')\ncheck()\n")
        self.observe("python", "stack", self.failing(sys.executable, self.root / "failure.py"))
        # An explicit threshold fixture (not a measured performance claim).
        self.perf("threshold", 101)
        self.write_manifest()
        result = self.report()
        self.assertEqual("mossrail.diagnostics-report/v1", result["schema"])
        self.assertFalse(result["clean"])
        self.assertEqual(digest(self.manifest.read_bytes()), result["manifest_sha256"])
        rows = result["diagnostics"]
        ids = {row["id"] for row in rows}
        self.assertEqual({"compiler", "engine", "python", "threshold"}, ids)
        for row in rows:
            entry = next(x for x in self.entries if x["id"] == row["id"])
            self.assertEqual(entry["sha256"], row["evidence_sha256"])
            self.assertEqual(entry["domain"], row["domain"])
            self.assertTrue(row["documentation"])
            self.assertTrue(row["suggested_actions"])
        py = next(row for row in rows if row["id"] == "python")
        self.assertEqual("ValueError", py["cause"])
        self.assertEqual("failure.py", py["stack"][-1]["file"])
        self.assertEqual("check", py["stack"][-1]["function"])
        self.assertNotIn("details-only-in-raw-traceback", json.dumps(result))
        self.assertNotIn(str(self.root), json.dumps(result))
        self.assertEqual(result, self.report(clean=True, code=3))

    def test_grouping_baseline_and_clean_gates(self):
        self.perf("first", 101)
        self.perf("second", 101)
        self.write_manifest()
        initial = self.report()
        baseline = initial["baseline"]
        self.assertEqual("mossrail.diagnostic-baseline/v1", baseline["schema"])
        self.assertEqual(1, len(initial["groups"]))
        self.assertEqual([2], sorted(row["count"] for row in baseline["groups"]))
        (self.root / "baseline.json").write_text(json.dumps(baseline))
        self.perf("third", 101)
        self.write_manifest("baseline.json")
        current = self.report(clean=True, code=3)
        self.assertFalse(current["clean"])
        self.assertEqual({"new": [], "resolved": [], "decreased": [],
                          "increased": [{"key": baseline["groups"][0]["key"], "before": 2,
                                         "after": 3, "delta": 1}]}, current["regressions"])
        self.assertEqual([3], sorted(row["count"] for row in current["baseline"]["groups"]))
        self.entries.clear()
        self.perf("within", 99)
        self.write_manifest()
        self.assertTrue(self.report(clean=True)["clean"])

    def test_changed_observation_is_rejected(self):
        file = self.perf("original", 101)
        self.write_manifest()
        file.write_bytes(file.read_bytes() + b"\n")
        proc = subprocess.run([ROOT / "mossrail", "--workspace", self.root, "diagnostics",
                               "report", "--manifest", self.manifest.name], cwd=self.root,
                              capture_output=True, timeout=25)
        self.assertNotEqual(proc.returncode, 0)
        result = json.loads(proc.stdout or proc.stderr)
        self.assertNotEqual("mossrail.diagnostics-report/v1", result.get("schema"))
        self.assertIn("MR_DIAGNOSTICS_PIN", json.dumps(result))


if __name__ == "__main__":
    unittest.main()
