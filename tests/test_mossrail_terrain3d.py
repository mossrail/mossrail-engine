"""Run the heightfield tooling and the actual native maquette consumer."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools/mossrail_terrain3d.py"
ENGINE = ROOT / "build/engine"


class Terrain3D(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def cli(self, code, *arguments):
        result = subprocess.run([sys.executable, str(CLI), "--root", str(self.root), *arguments],
                                text=True, capture_output=True, timeout=10, check=False)
        self.assertEqual(result.returncode, code, result.stdout+result.stderr)
        self.assertFalse(result.stderr)
        return json.loads(result.stdout)

    def read(self, name):
        return json.loads((self.root / name).read_text())

    def native(self, filename, out):
        result = subprocess.run([str(ENGINE), "workshop", "maquette",
                                 "--in", str(self.root / filename), "--out", str(self.root / out)],
                                text=True, capture_output=True, check=True, timeout=15)
        report = json.loads(result.stdout)
        with Image.open(self.root / out / "obliqua.png") as im:
            self.assertEqual(im.size, (128, 128))
            self.assertIsNotNone(im.getbbox())
            digest = hashlib.sha256(im.convert("RGBA").tobytes()).hexdigest()
        return report, digest

    def test_create_edit_export_repeat_and_native(self):
        self.cli(0, "init", "--cols", "4", "--rows", "3", "--step-x", "2", "--step-z", "1",
                 "--out", "flat.json")
        flat = (self.root / "flat.json").read_bytes()
        r = self.cli(0, "sculpt", "--source", "flat.json", "--out", "hill.json",
                     "--x", "1", "--z", "1", "--mode", "add", "--value", "2", "--radius", "1")
        self.assertEqual(r["changed_samples"], 5)
        self.assertEqual(self.read("hill.json")["heights"],
                         [[0, 2, 0, 0], [2, 2, 2, 0], [0, 2, 0, 0]])
        self.assertEqual((self.root / "flat.json").read_bytes(), flat)
        result = self.cli(0, "export", "--source", "hill.json", "--out", "hill_mesh.json")
        other = self.cli(0, "export", "--source", "hill.json", "--out", "repeat.json")
        self.assertEqual(result["output"]["sha256"], other["output"]["sha256"])
        self.assertEqual(result["source_bounds"], {"min": [0, 0, 0], "max": [6, 2, 2]})
        self.assertEqual((result["vertices"], result["triangles"]), (12, 12))
        mesh = self.read("hill_mesh.json")["meshes"][0]
        self.assertEqual(mesh["triangles"][:2], [[0, 4, 5], [0, 5, 1]])
        self.assertAlmostEqual(mesh["vertices"][5][1], 2/3)
        report, hash_a = self.native("hill_mesh.json", "hill_proof")
        self.assertEqual(report["triangles"], 12)
        self.assertTrue(all(not v["clipped"] and v["pixels"] > 100 for v in report["views"]))
        self.assertEqual(self.native("repeat.json", "repeat_proof")[1], hash_a)
        self.cli(0, "export", "--source", "flat.json", "--out", "flat_mesh.json")
        self.assertNotEqual(self.native("flat_mesh.json", "flat_proof")[1], hash_a)

    def test_sampler_follows_fixed_diagonal_and_world_steps(self):
        doc = {"version": 1, "step": [2, 4], "heights": [[0, 12], [4, 8]],
               "material": ["#112233", "#223344", "#334455"]}
        (self.root / "scene.json").write_text(json.dumps(doc))
        def sample(x, z):
            return self.cli(0, "sample", "--source", "scene.json",
                            "--x", str(x), "--z", str(z))["sample"]
        a, b = sample(1.5, 1), sample(.5, 3)
        self.assertEqual(a, {"at": [1.5, 8, 1], "cell": [0, 0], "triangle": "abc"})
        self.assertEqual(b, {"at": [.5, 4, 3], "cell": [0, 0], "triangle": "adc"})
        self.assertEqual(sample(2, 4)["at"][1], 8)
        self.assertEqual(sample(1, 2)["at"][1], 4)

    def test_rejections_do_not_mutate_or_overwrite(self):
        self.cli(0, "init", "--cols", "17", "--rows", "13", "--height", "128",
                 "--out", "max.json")
        r = self.cli(0, "export", "--source", "max.json", "--out", "mesh.json")
        self.assertEqual(r["triangles"], 384)
        self.assertEqual(self.native("mesh.json", "max_proof")[0]["triangles"], 384)
        mesh_bytes = (self.root / "mesh.json").read_bytes()
        cases = [
            ("MR_TERRAIN3D_BUDGET", ("init", "--cols", "18", "--rows", "13", "--out", "invalid.json")),
            ("MR_TERRAIN3D_EXISTS", ("export", "--source", "max.json", "--out", "mesh.json")),
            ("MR_ASSET_PATH", ("export", "--source", "max.json", "--out", "../escaped.json")),
            ("MR_TERRAIN3D_HEIGHT", ("sculpt", "--source", "max.json", "--out", "illegal.json",
                                     "--x", "1", "--z", "1", "--mode", "add", "--value", "1")),
            ("MR_TERRAIN3D_SAMPLE", ("sample", "--source", "max.json", "--x", "-.5", "--z", "0")),
        ]
        for error, command in cases:
            with self.subTest(command=command):
                self.assertEqual(self.cli(2, *command)["diagnostics"][0]["code"], error)
        self.assertEqual((self.root / "mesh.json").read_bytes(), mesh_bytes)
        self.assertFalse((self.root / "invalid.json").exists())
        self.assertFalse((self.root / "illegal.json").exists())
        self.assertFalse(list(self.root.glob(".tmp-*")))


if __name__ == "__main__":
    if len(sys.argv) == 2 and not sys.argv[1].startswith("-"):
        ENGINE = Path(sys.argv.pop(1)).resolve()
    unittest.main()
