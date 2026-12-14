#!/usr/bin/env python3
"""Exercise the actual static import boundary with benign local GLTF data."""
import base64
import copy
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "build/engine"
METADATA = "round-table-notes-ignored-987"
VERTICES = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0)


def model():
    return {
        "asset": {"version": "2.0"},
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
        "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"}],
        "bufferViews": [{"buffer": 0, "byteLength": len(VERTICES)}],
        "buffers": [{"byteLength": len(VERTICES),
                     "uri": "data:application/octet-stream;base64," +
                            base64.b64encode(VERTICES).decode("ascii")}],
    }


class NativeImportBoundary(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="mossrail-native-import-")
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.source = self.folder / "model.gltf"
        self.target = self.folder / "maquette.json"

    def call(self, document, *, error=None):
        raw = json.dumps(document).encode("utf-8") if isinstance(document, dict) else document
        self.source.write_bytes(raw)
        before = {p.name: p.read_bytes() for p in self.folder.iterdir()}
        proc = subprocess.run([str(ENGINE), "mesh", "import", "--in", str(self.source),
                               "--out", str(self.target), "--json"], cwd=self.folder,
                              capture_output=True, text=True, timeout=10)
        self.assertLess(len(proc.stdout) + len(proc.stderr), 4096)
        report = json.loads(proc.stdout)
        if error is not None:
            self.assertEqual(proc.returncode, 1, (proc.stdout, proc.stderr))
            self.assertIs(report["ok"], False)
            self.assertEqual(report["code"], "mesh_import")
            if error:
                self.assertIn(error, report["message"])
            self.assertEqual({p.name: p.read_bytes() for p in self.folder.iterdir()}, before)
        else:
            self.assertEqual(proc.returncode, 0, (proc.stdout, proc.stderr))
            self.assertEqual(set(p.name for p in self.folder.iterdir()), set(before) | {self.target.name})
            self.assertEqual(self.source.read_bytes(), raw)
        return report

    def test_extra_metadata_is_inert(self):
        initial = model()
        normal = self.call(initial)
        baseline = self.target.read_bytes()
        self.target.unlink()
        with_notes = copy.deepcopy(initial)
        with_notes["extras"] = {"notes": METADATA, "references": ["unused-local-notes.txt"]}
        with_notes["nodes"][0]["extras"] = {"display": METADATA}
        result = self.call(with_notes)
        self.assertEqual(result["triangle_count"], 1)
        self.assertNotEqual(normal["input_hash"], result["input_hash"])
        self.assertEqual(normal["maquette_hash"], result["maquette_hash"])
        self.assertEqual(baseline, self.target.read_bytes())
        self.assertNotIn(METADATA, json.dumps(result))
        self.assertNotIn(METADATA.encode(), baseline)

    def test_invalid_input_does_not_create_or_replace_output(self):
        bad_accessor = model()
        bad_accessor["accessors"][0]["count"] = 4
        declared_budget = model()
        declared_budget["buffers"][0]["byteLength"] = 64 * 1024 * 1024
        for preset in (False, True):
            if preset:
                self.target.write_bytes(b"keep previous export\n")
            for document, error in ((b'{"asset":', ""), (bad_accessor, "exceeds declared bounds"),
                                    (declared_budget, "expected integer in")):
                with self.subTest(existing_output=preset, diagnostic=error):
                    self.call(document, error=error)

    def test_unavailable_local_resource_does_not_write(self):
        external = model()
        external["buffers"][0]["uri"] = "missing-mesh.bin"
        self.call(external, error="missing")
        (self.folder / "missing-mesh.bin").write_bytes(VERTICES[:-1])
        self.call(external, error="file length")
        (self.folder / "missing-mesh.bin").write_bytes(VERTICES)
        self.assertEqual(self.call(external)["triangle_count"], 1)


if __name__ == "__main__":
    if len(sys.argv) == 2 and not sys.argv[1].startswith("-"):
        ENGINE = Path(sys.argv.pop()).resolve()
    unittest.main()
