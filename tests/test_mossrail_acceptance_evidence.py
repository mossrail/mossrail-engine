"""Exercise the local production evidence trust boundary and reproducible gate capture."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/mossrail_acceptance_evidence.py"
sys.path.insert(0, str(ROOT / "tools"))

from mossrail_acceptance_evidence import capture, encode, EvidenceError, sha, verify


def restamp(receipt):
    receipt["receipt_sha256"] = sha(encode({k: v for k, v in receipt.items() if k != "receipt_sha256"}))
    return receipt


class EvidenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sample = capture(["ledger"])

    def test_real_gate_and_machine_readable_report(self):
        result = verify(self.sample)
        self.assertEqual(result["gate_count"], 1)
        self.assertEqual(result["gates_passed"], 1)
        self.assertEqual(result["requirements_accepted"], 0)
        self.assertEqual(result["partial_evidence_for"], [66, 75])
        self.assertEqual(result["commands_executed"], 0)
        self.assertEqual(self.sample["tests"][0]["kind"], "structural")
        p = subprocess.run([sys.executable, str(TOOL), "verify"],
                           input=encode(self.sample), capture_output=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout), result)

    def test_verify_ignores_and_rejects_receipt_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            mark = Path(tmp, "MUST_NOT_EXIST")
            bad = deepcopy(self.sample)
            bad["tests"][0]["command"] = ["touch", str(mark)]
            restamp(bad)
            p = subprocess.run([sys.executable, str(TOOL), "verify"], input=encode(bad), capture_output=True)
            self.assertEqual(p.returncode, 2)
            self.assertEqual(json.loads(p.stderr)["error"]["code"], "MR_EVIDENCE_GATE")
            self.assertFalse(mark.exists())

    def test_receipt_integrity_and_test_mapping(self):
        report = deepcopy(self.sample)
        report["tests"][0]["requirements"][0]["id"] = 42
        with self.assertRaisesRegex(EvidenceError, "Receipt SHA"):
            verify(report)
        with self.assertRaisesRegex(EvidenceError, "trusted gate catalog"):
            verify(restamp(report))
        log = deepcopy(self.sample)
        log["tests"][0]["stdout"]["data"] = "YWx0ZXJlZA=="
        with self.assertRaisesRegex(EvidenceError, "Embedded log digest"):
            verify(restamp(log))

    def test_artifact_tampering_symlinks_and_exact_footprint(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path in self.sample["artifacts"]:
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / path, target)
            self.assertTrue(verify(self.sample, root)["verified"])
            target = root / "tests/requirements_ledger.py"
            target.write_bytes(target.read_bytes() + b"\n# changed\n")
            with self.assertRaisesRegex(EvidenceError, "Artifact digest"):
                verify(self.sample, root)
            target.unlink()
            target.symlink_to("/etc/passwd")
            p = subprocess.run([sys.executable, str(TOOL), "verify", "--workspace", tmp],
                               input=encode(self.sample), capture_output=True)
            self.assertEqual(p.returncode, 2)
            self.assertNotIn(b"root:", p.stdout + p.stderr)
        extra = deepcopy(self.sample)
        extra["artifacts"]["../wrong.json"] = {"sha256": "0" * 64, "bytes": 0}
        with self.assertRaisesRegex(EvidenceError, "Artifact list"):
            verify(restamp(extra))

    def test_failure_is_not_accepted(self):
        receipt = deepcopy(self.sample)
        receipt["tests"][0]["exit_code"] = 3
        receipt["tests"][0]["passed"] = False
        result = verify(restamp(receipt))
        self.assertEqual(result["partial_evidence_for"], [])
        self.assertEqual(result["gates_passed"], 0)
        self.assertEqual(result["requirements_accepted"], 0)

    def test_catalog_gate_only(self):
        with self.assertRaisesRegex(EvidenceError, "catalog gates"):
            capture(["arbitrary"])
        with self.assertRaisesRegex(EvidenceError, "catalog gates"):
            capture(["ledger", "ledger"])


if __name__ == "__main__":
    unittest.main()
