"""Prove content identity rather than filesystem timestamp identity."""
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_build_identity import compare,file_identity,fingerprint
from mossrail_document import Fault

class BuildIdentity(unittest.TestCase):
    def test_selected_content_and_declared_dependencies_are_comparable(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=root/'src';src.mkdir()
            f=src/'program.cpp';f.write_bytes(b'unsigned item=1;\n')
            origin=fingerprint(root,include=('src',))
            os.utime(f,(10,10))
            self.assertEqual(origin,fingerprint(root,include=('src',)))
            (src/'build').mkdir();(src/'build'/'stale.o').write_bytes(b'not an input')
            self.assertEqual(origin,fingerprint(root,include=('src',)))
            before={"source_sha256":origin["sha256"],"dependencies":{"compiler":"fixed"},
                    "artifacts":{"output":file_identity(f)},"duration_ms":12}
            self.assertTrue(compare(before,{**before,"duration_ms":25})["reproducible"])
            f.write_bytes(b'unsigned item=2;\n');os.utime(f,(10,10))
            later=fingerprint(root,include=('src',))
            self.assertNotEqual(origin,later)
            rec=compare(before,{**before,"source_sha256":later["sha256"],"artifacts":{"output":file_identity(f)}})
            self.assertEqual(rec["mismatches"],["source_sha256","artifacts"])
            (src/'linked.cpp').symlink_to(f)
            with self.assertRaises(Fault):
                fingerprint(root,include=('src',))
            with self.assertRaises(Fault):
                file_identity(src/'linked.cpp')

if __name__=='__main__':unittest.main()
