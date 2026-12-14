"""Numerical/read-only adapters used by the actual specialized workspace."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_build_package import build
from mossrail_document import Fault, Workspace
from mossrail_specialized_ops import TABLE, TOOLS, inspect_build_package, inspect_data_table


class SpecializedOps(unittest.TestCase):
    def test_samples_perform_real_read_only_projections(self):
        with Workspace(ROOT, ROOT / "build/engine", read_only=True) as workspace:
            output = {name: row["handler"](workspace, **row["sample"]) for name, row in TOOLS.items()}
            loc = output["localization"]
            self.assertEqual(loc["fallback"], "pt-BR")
            self.assertIn("ja", {row["id"] for row in loc["locales"]})
            self.assertGreater(loc["row_count"], 10)
            self.assertTrue(loc["roundtrip_equal"])
            deps = output["asset-dependencies"]
            self.assertTrue(deps["ok"])
            self.assertEqual((len(deps["nodes"]), len(deps["edges"])), (23, 25))
            known = {n["path"] for n in deps["nodes"]}
            self.assertTrue(all(row["source"] in known and row["target"] in known for row in deps["edges"]))
            plan = output["build-package"]["plan"]
            self.assertEqual((plan["profile"], plan["target"]), ("release", "engine"))
            self.assertIn("-DNDEBUG", plan["make_vars"]["CXXFLAGS"])

    def test_table_preview_requires_current_source_and_does_not_commit(self):
        source = ROOT / TABLE
        before = source.read_bytes()
        with Workspace(ROOT, ROOT / "build/engine", read_only=True) as workspace:
            table = inspect_data_table(workspace)
            row = table["rows"][0]
            edit = {"id": row["id"], "column": "auto_buy", "value": not row["auto_buy"]}
            preview = inspect_data_table(workspace, edit=edit, expected_revision=table["source_sha256"])
            self.assertEqual(preview["preview"]["before"], row["auto_buy"])
            self.assertEqual(preview["preview"]["after"], edit["value"])
            self.assertEqual(table, inspect_data_table(workspace))
            with self.assertRaises(Fault) as caught:
                inspect_data_table(workspace, edit=edit, expected_revision="0" * 64)
            self.assertEqual(caught.exception.data["code"], "MR_SPECIALIZED_TABLE_CONFLICT")
        self.assertEqual(source.read_bytes(), before)

    def test_build_package_handler_reuses_real_ed25519_verifier(self):
        with tempfile.TemporaryDirectory(prefix="mr-special-package-") as name:
            root = Path(name)
            key = subprocess.run(["/usr/bin/openssl", "genpkey", "-algorithm", "ED25519"],
                                 capture_output=True, check=True, timeout=8).stdout
            pub = subprocess.run(["/usr/bin/openssl", "pkey", "-pubout"], input=key,
                                 capture_output=True, check=True, timeout=8).stdout
            artifact = build({"metadata.json": b'{"scope":"local"}'}, key)
            (root / "package.tgz").write_bytes(artifact)
            (root / "test.pub").write_bytes(pub)
            with Workspace(root, ROOT / "build/engine", read_only=True) as workspace:
                result = inspect_build_package(workspace, file="package.tgz", public_key="test.pub")
                self.assertEqual(result["verification"]["manifest"]["files"][0]["path"], "metadata.json")
                with self.assertRaises(Fault):
                    inspect_build_package(workspace, file="package.tgz")
            self.assertEqual(sorted(f.name for f in root.iterdir()), ["package.tgz", "test.pub"])


if __name__ == "__main__":
    unittest.main()
