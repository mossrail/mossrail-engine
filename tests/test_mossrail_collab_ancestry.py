import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import mossrail_collab_ancestry as ancestry
from mossrail_collab_git import ReviewError


class Ancestry(unittest.TestCase):
    def setUp(self):
        repo = tempfile.TemporaryDirectory(prefix="mossrail-ancestry-")
        self.addCleanup(repo.cleanup)
        self.repo = Path(repo.name)
        self.env = {
            "PATH": os.environ["PATH"], "HOME": repo.name,
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_AUTHOR_NAME": "Fixture", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
            "GIT_COMMITTER_NAME": "Fixture", "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        }
        self.git("init", "-q", "--bare", "--object-format=sha1")
        self.fd = os.open(self.repo / "objects", os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.fd)
        self.tree = self.git("mktree", data=b"")
        self.root = self.commit("root")
        self.left = self.commit("left", self.root)
        self.right = self.commit("right", self.root)
        self.merge = self.commit("merge", self.left, self.right)

    def git(self, *args, data=None):
        return subprocess.run(("git", *args), cwd=self.repo, env=self.env,
                              input=data, check=True, capture_output=True).stdout.decode().strip()

    def commit(self, title, *parents):
        return self.git("commit-tree", self.tree, "-m", title,
                        *(x for parent in parents for x in ("-p", parent)))

    def verify(self, old, new):
        return ancestry.verify_fast_forward(old, new, self.fd)

    def deny(self, old, new, code):
        with self.assertRaises(ReviewError) as exc:
            self.verify(old, new)
        self.assertEqual(code, exc.exception.code)

    def test_history_ancestry_matches_git(self):
        for old in (self.root, self.left, self.right, self.merge):
            for new in (self.root, self.left, self.right, self.merge):
                oracle = subprocess.run(("git", "merge-base", "--is-ancestor", old, new),
                                        cwd=self.repo, env=self.env, check=False)
                if oracle.returncode == 0:
                    self.assertIs(self.verify(old, new), True)
                else:
                    self.assertEqual(oracle.returncode, 1)
                    self.deny(old, new, ancestry.NON_FAST_FORWARD)

    def test_equal_pin_requires_verified_commit(self):
        self.deny(self.tree, self.tree, ancestry.CORRUPT)
        self.deny("a"*40, "a"*40, "MR_COLLAB_GIT_OBJECT_UNAVAILABLE")
        for invalid in (None, "HEAD", "A"*40, "0"*40):
            self.deny(invalid, self.root, "MR_COLLAB_GIT_PIN")

    def test_no_packed_fallback(self):
        self.git("update-ref", "refs/heads/main", self.merge)
        self.git("repack", "-ad")
        self.deny(self.root, self.merge, "MR_COLLAB_GIT_OBJECT_UNAVAILABLE")

    def test_missing_intermediate_rejects_without_witness(self):
        deeper = self.commit("deeper", self.left)
        (self.repo / "objects" / self.left[:2] / self.left[2:]).unlink()
        self.deny(self.root, deeper, "MR_COLLAB_GIT_OBJECT_UNAVAILABLE")

    def test_limits(self):
        deeper = self.commit("deeper", self.merge)
        with patch.object(ancestry, "MAX_OBJECTS", 3):
            self.deny(self.root, deeper, ancestry.LIMIT)
        with patch.object(ancestry, "MAX_PARENTS", 1):
            self.deny(self.right, self.merge, ancestry.LIMIT)
        with patch.object(ancestry, "MAX_HEADER_BYTES", 12):
            self.deny(self.root, self.root, ancestry.LIMIT)

    def test_malformed_structural_headers(self):
        # Fixture objects are intentionally incomplete ordinary local data.
        ending = b"author A <a@b> 1 +0000\ncommitter A <a@b> 1 +0000\n\nmsg\n"
        first = f"tree {self.tree}\n".encode()
        for malformed in (first, first+b"parent not-an-oid\n"+ending,
                          first+ending.replace(b"\n\n", b"\nparent extra\n\n")):
            oid = self.git("hash-object", "--literally", "-w", "-t", "commit",
                           "--stdin", data=malformed)
            self.deny(oid, oid, ancestry.CORRUPT)


if __name__ == "__main__":
    unittest.main()
