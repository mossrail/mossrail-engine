#!/usr/bin/env python3
"""Compile and link real GLSL ES using the documented offline CLI."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/mossrail_shader_quality.py"
VERTEX = """#version 300 es
out highp vec2 uv;
void main() {
  uv = vec2(0.5);
  gl_Position = vec4(0.0, 0.0, 0.0, 1.0);
}
"""
FRAGMENT = """#version 300 es
precision highp float;
in highp vec2 uv;
out vec4 color;
void main() { color = vec4(uv, 0.0, 1.0); }
"""


class ShaderQuality(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.fragment = self.root / "mesh.frag"
        self.vertex = self.root / "mesh.vert"
        self.vertex.write_text(VERTEX)
        self.fragment.write_text(FRAGMENT)

    def run_check(self, code, fragment="mesh.frag"):
        proc = subprocess.run([sys.executable, str(TOOL), "--root", str(self.root),
                               "--vertex", self.vertex.name, "--fragment", fragment],
                              capture_output=True, text=True, check=False, timeout=20)
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        self.assertFalse(proc.stderr, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["schema"], "mossrail.shader-quality/v1")
        self.assertEqual(report["ok"], code == 0)
        return report

    def test_valid_pair_compiles_and_links(self):
        r = self.run_check(0)
        self.assertEqual(r["backend"]["kind"], "egl-gles")
        self.assertTrue(r["backend"]["gl_version"].startswith("OpenGL ES 3."))
        self.assertTrue(r["stages"]["vertex"]["ok"] and r["stages"]["fragment"]["ok"] and r["link"]["ok"])
        self.assertEqual(self.vertex.read_text(), VERTEX)
        self.assertEqual(self.fragment.read_text(), FRAGMENT)

    def test_bad_fragment_compiles_failure_without_link(self):
        self.fragment.write_text(FRAGMENT.replace("vec4(uv, 0.0, 1.0)", "missing_name"))
        r = self.run_check(1)
        self.assertIsNone(r["link"])
        self.assertTrue(r["stages"]["vertex"]["ok"])
        self.assertEqual(r["diagnostics"][0]["code"], "MR_SHADER_COMPILE")
        self.assertEqual(r["diagnostics"][0]["stage"], "fragment")
        self.assertTrue(r["diagnostics"][0]["log"])

    def test_mismatched_varying_compiles_but_fails_link(self):
        self.fragment.write_text(FRAGMENT.replace("vec2 uv", "vec3 uv").replace("uv, 0.0, 1.0", "uv, 1.0"))
        r = self.run_check(1)
        self.assertTrue(r["stages"]["vertex"]["ok"] and r["stages"]["fragment"]["ok"])
        self.assertFalse(r["link"]["ok"])
        self.assertEqual(r["diagnostics"][0]["code"], "MR_SHADER_LINK")
        self.assertTrue(r["diagnostics"][0]["log"])

    def test_rejects_size_version_and_path_before_compiling(self):
        self.assertEqual(self.run_check(2, "../mesh.frag")["diagnostics"][0]["code"], "MR_ASSET_PATH")
        (self.root / "alias.frag").symlink_to(self.fragment)
        self.assertEqual(self.run_check(2, "alias.frag")["diagnostics"][0]["code"], "MR_ASSET_NOT_PLAIN_FILE")
        self.fragment.write_text(FRAGMENT.replace("300 es", "310 es"))
        self.assertEqual(self.run_check(2)["diagnostics"][0]["code"], "MR_SHADER_VERSION")
        self.fragment.write_text(FRAGMENT + "x" * 32768)
        self.assertEqual(self.run_check(2)["diagnostics"][0]["code"], "MR_ART_LIMIT")


if __name__ == "__main__":
    unittest.main()
