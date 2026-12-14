#!/usr/bin/env python3
"""Source-only transport and replay on a real legacy portable project."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
import unittest
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))

from mossrail_document import Fault
from mossrail_foundation_custody import build, run

SEED="demos/portable/ronda-neon"
SPEC={"source":SEED,"actor":"keeper","dialogue":"PORTABLE PROJECT CUSTODY.",
      "ticks":200,"include_design":True}


class Custody(unittest.TestCase):
    def test_editable_package_and_cold_native_replay(self):
        path=ROOT/SEED/"project.json"
        original=path.read_bytes()
        pkg,r=build(ROOT,SPEC)
        self.assertTrue(r["backend"]["cold_replay_byte_identical"])
        self.assertEqual(r["backend"]["frames"],200)
        self.assertEqual(sha256(pkg).hexdigest(),r["package"]["sha256"])
        self.assertEqual(r["unchanged_source_files"],17)
        with zipfile.ZipFile(BytesIO(pkg)) as z:
            self.assertNotIn("build/engine",z.namelist())
            modified=json.loads(z.read("project.json"))
            changed=json.loads(original)
            changed["actors"][0]["dialogue"]=SPEC["dialogue"]
            self.assertEqual(modified,changed)
            for item in r["package"]["manifest"]["files"]:
                if item["path"]!="project.json":
                    self.assertEqual(z.read(item["path"]),(ROOT/SEED/item["path"]).read_bytes())
        self.assertEqual(path.read_bytes(),original)
        self.assertEqual(run(ROOT,SPEC)["package"]["sha256"],r["package"]["sha256"])

    def test_bad_typed_requests(self):
        for spec in ({**SPEC,"source":"../ronda-neon"},{**SPEC,"actor":"missing"},
                     {**SPEC,"ticks":301},{**SPEC,"extra":"file"}):
            with self.assertRaises(Fault):
                run(ROOT,spec)


if __name__=="__main__":
    unittest.main()
