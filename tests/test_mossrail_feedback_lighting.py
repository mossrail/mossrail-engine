"""The lighting overlay uses two genuine renderer passes with identical telemetry."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from runtime_scene_effects import fixture

ROOT=Path(__file__).resolve().parents[1]
ENGINE=ROOT/"build/engine"


class FeedbackLighting(unittest.TestCase):
    def test_authored_light_changes_real_native_pixels_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            fixture(root/"project")
            before={p.relative_to(root):p.read_bytes() for p in (root/"project").rglob("*") if p.is_file()}
            call=subprocess.run([ROOT/"mossrail","--workspace",root,"--engine",ENGINE,"feedback","capture",
                                 "--project","project/project.json","--input","project/input.json",
                                 "--frames","30","--out",root/"proof","--lighting"],
                                capture_output=True,timeout=15)
            self.assertEqual(call.returncode,0,call.stderr)
            result=json.loads(call.stdout)["samples"][0]
            self.assertGreater(result["lighting"]["changed_pixels"],0)
            self.assertTrue((root/"proof"/result["files"]["lighting"]).is_file())
            self.assertNotEqual(result["lighting"]["source_sha256"],result["lighting"]["neutral_sha256"])
            self.assertEqual(before,{p.relative_to(root):p.read_bytes() for p in (root/"project").rglob("*") if p.is_file()})


if __name__=="__main__":
    if len(sys.argv)==2 and not sys.argv[1].startswith("-"):
        ENGINE=Path(sys.argv.pop()).resolve()
    unittest.main()
