"""Actual offscreen GL compute dispatch and shader-storage readback."""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_document import Fault
from mossrail_shader_compute import compute


class Compute(unittest.TestCase):
    def test_dispatch_and_readback_in_each_software_backend(self):
        environment = {"EGL_PLATFORM": "surfaceless", "LIBGL_ALWAYS_SOFTWARE": "1",
                       "MESA_SHADER_CACHE_DISABLE": "true"}
        samples = [0, 1, 7, 13, 683, 23, 65535, 380, 5]
        expected = [(x * 65535 + 65535) & 0xffffffff for x in samples]
        with patch.dict(os.environ, environment):
            for target, backend in (("gles", "egl-gles"), ("desktop", "egl-opengl")):
                with self.subTest(target=target):
                    result = compute(target, samples, 65535, 65535)
                    self.assertEqual(result["backend"]["kind"], backend)
                    self.assertEqual(result["values"], expected)
                    self.assertEqual(result["dispatch_groups"], 2)
                    whole = compute(target, list(range(64)), 0, 11)
                    self.assertEqual(whole["values"], [11] * 64)
                    self.assertEqual(whole["dispatch_groups"], 8)

    def test_bad_input_rejected_before_gl(self):
        for target, xs, scale, bias in (
            ("vulkan", [1], 1, 0),
            ("gles", [], 1, 0),
            ("gles", [1] * 65, 1, 0),
            ("gles", [True], 1, 0),
            ("gles", [1], 65536, 0),
            ("desktop", [1], 2, -1),
        ):
            with self.assertRaises(Fault) as caught:
                compute(target, xs, scale, bias)
            self.assertIn(caught.exception.data["code"], {"MR_SHADER_COMPUTE_TARGET", "MR_SHADER_COMPUTE_INPUT"})


if __name__ == "__main__":
    unittest.main()
