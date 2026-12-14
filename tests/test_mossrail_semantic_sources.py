"""Independent source snapshot, safety and projection-cache regressions."""
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))

from mossrail_semantic_sources import (MAX_SOURCE, SCHEMA, SemanticSourceError, SourceTree)


class SnapshotTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="mossrail-semantic-sources-")
        self.addCleanup(folder.cleanup)
        self.parent = Path(folder.name)
        self.root = self.parent/"workspace"
        (self.root/"src").mkdir(parents=True)
        (self.root/"docs").mkdir()
        self.calls = []
        self.index = SourceTree(self.root,self.project)
        self.write("src/main.cpp",b"int main() { return 1; }\n")
        self.write("src/util.py",b"raise AssertionError('this file is data, not code')\n")
        self.write("docs/guide.md","# Desenho\nTécnica\n".encode("utf-8"))
        self.write("game.json",b'{"private":"EXPLICIT_JSON_ONLY"}')
        self.write("secrets.json",b'{"secrets":"DO_NOT_READ"}')
        self.write("docs/credentials.md",b"DO_NOT_READ")
        self.write("docs/account_secrets.md",b"DO_NOT_READ")
        (self.root/"private").mkdir()
        self.write("private/future.cpp",b"DO_NOT_READ")
        (self.root/".env").write_text("DO_NOT_READ")
        self.write("src/sample.cpp",b"bad\x00file")
        self.write("src/packed.md",b"\xff\xfe\x80")
        self.write("src/sample.zip",b"\x50\x4b")
        (self.parent/"outside").mkdir()
        (self.parent/"outside/out.cpp").write_text("DO_NOT_READ")
        (self.root/"src/escape.hpp").symlink_to(self.parent/"outside/out.cpp")
        (self.root/"src/redirect").symlink_to(self.parent/"outside",target_is_directory=True)
        os.mkfifo(self.root/"src/fifo.cpp",0o600)
        os.link(self.parent/"outside/out.cpp",self.root/"src/shared.cpp")

    def write(self,file,content):
        (self.root/file).write_bytes(content)

    def project(self,path,text):
        if "DO_NOT_READ" in text:
            raise AssertionError("an excluded document reached the projector")
        self.calls.append((path,text))
        return {"line_count":len(text.splitlines()),"first":text.splitlines()[0] if text else None}

    def test_whole_tree_and_explicit_json(self):
        result = self.index.refresh(["."])
        self.assertEqual(result["schema"],SCHEMA)
        self.assertEqual([x["path"] for x in result["files"]],["docs/guide.md","src/main.cpp","src/util.py"])
        self.assertEqual(result["changed"],["docs/guide.md","src/main.cpp","src/util.py"])
        self.assertEqual(result["removed"],[])
        self.assertEqual(result["reused"],0)
        self.assertEqual(result["nontext_ignored"],2)
        self.assertEqual(len(self.calls),3)
        self.assertEqual(self.index.refresh(["src","docs"])["revision"],result["revision"])
        self.assertEqual(len(self.calls),3)
        with_json = self.index.refresh([".","game.json","docs/guide.md"])
        self.assertEqual(with_json["changed"],["game.json"])
        self.assertEqual(with_json["reused"],3)
        self.assertEqual(len(self.calls),4)
        self.assertEqual(with_json["files"][1]["projection"]["first"],'{"private":"EXPLICIT_JSON_ONLY"}')
        self.assertFalse((self.root/".mossrail").exists())

    def test_exact_byte_changes_removals_and_copy_isolation(self):
        before = self.index.refresh(["src","docs/guide.md"])
        original = (self.root/"src/main.cpp").stat()
        self.write("src/main.cpp",b"int main() { return 2; }\n")
        os.utime(self.root/"src/main.cpp",ns=(original.st_atime_ns,original.st_mtime_ns))
        (self.root/"docs/guide.md").unlink() # selector existed in the prior refresh
        (self.root/"src/util.py").unlink()
        self.write("src/new.hpp",b"#pragma once\n")
        after = self.index.refresh(["src","docs/guide.md"])
        self.assertNotEqual(after["revision"],before["revision"])
        self.assertEqual(after["changed"],["src/main.cpp","src/new.hpp"])
        self.assertEqual(after["removed"],["docs/guide.md","src/util.py"])
        self.assertEqual(after["reused"],0)
        after["files"][0]["projection"]["first"]="tampered caller"
        again = self.index.refresh(["docs/guide.md","src"])
        self.assertEqual(again["reused"],2)
        self.assertEqual(again["revision"],after["revision"])
        self.assertEqual(again["changed"],[])
        self.assertEqual(again["removed"],[])
        self.assertEqual(again["files"][0]["projection"]["first"],"int main() { return 2; }")

    def test_explicit_refusals(self):
        for file in ("docs/credentials.md","docs/account_secrets.md","secrets.json","private/future.cpp",
                     ".env","../outside/out.cpp","/etc/passwd","src/escape.hpp","src/redirect/out.cpp",
                     "src/fifo.cpp","src/shared.cpp","src/sample.zip","src/sample.cpp","src/missing.md"):
            with self.subTest(file=file),self.assertRaises(SemanticSourceError):
                self.index.refresh([file])
        self.assertEqual(self.calls,[])

    def test_limits_and_failed_refresh_is_atomic(self):
        before = self.index.refresh(["src/main.cpp"])
        self.write("src/oversized.cpp",b"x"*(MAX_SOURCE+1))
        with self.assertRaises(SemanticSourceError) as error:
            self.index.refresh(["src"])
        self.assertEqual(error.exception.code,"MR_SEMANTIC_LIMIT")
        still_cached = self.index.refresh(["src/main.cpp"])
        self.assertEqual(still_cached["revision"],before["revision"])
        self.assertEqual(still_cached["reused"],1)

        unstable_tree = SourceTree(self.root,lambda p,t: self._mutate(p,t))
        with self.assertRaises(SemanticSourceError):
            unstable_tree.refresh(["src/main.cpp"])
        self.write("src/main.cpp",b"int main() { return 1; }\n")
        def malformed_projection(_p,_t):
            return {"not-json":float("nan")}
        with self.assertRaises(SemanticSourceError):
            SourceTree(self.root,malformed_projection).refresh(["src/main.cpp"])

    def _mutate(self,path,text):
        self.write(path,b"edits from a racing tool\n")
        return {"text":text}


if __name__=="__main__":
    unittest.main()
