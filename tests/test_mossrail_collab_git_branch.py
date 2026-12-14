"""Provenance gate for explicit local loose Git branch assertions."""
import hashlib
import json
import os
import unittest
from unittest.mock import patch

import test_mossrail_collab_git as fixture
import mossrail_collab_git as subject


@unittest.skipUnless(fixture.GIT and os.name == "posix", "needs Git fixtures and POSIX no-follow")
class GitBranchProvenance(unittest.TestCase):
    git = fixture.CollaborationReviewTest.git
    setUp = fixture.CollaborationReviewTest.setUp

    def error(self, branch, code, *, pin=None):
        with self.assertRaises(subject.ReviewError) as caught:
            subject.review(self.clone, self.pin if pin is None else pin, ["keep.txt"], branch=branch)
        self.assertEqual(caught.exception.code, code)

    def test_real_nested_branch_receipt_and_no_git_process_or_config(self):
        self.git(self.clone, "branch", "feature/review", self.pin)
        real_open = os.open
        def guard(name, *args, **kwargs):
            self.assertNotIn(str(name), {"HEAD", "config", "index", "hooks", "packed-refs", "commondir", "alternates"})
            return real_open(name, *args, **kwargs)
        with patch("os.open", side_effect=guard), patch("subprocess.Popen", side_effect=AssertionError):
            legacy = subject.review(self.clone, self.pin, ["keep.txt"])
            result = subject.review(self.clone, self.pin, ["keep.txt"], branch="feature/review")
        self.assertNotIn("branch_provenance", legacy)
        self.assertEqual(result["rows"], legacy["rows"])
        self.assertEqual(result["branch_provenance"], {"ref": "refs/heads/feature/review",
                                                       "commit_oid": self.pin, "source": "local loose ref"})
        digest = result.pop("receipt_sha256")
        self.assertEqual(digest, hashlib.sha256(json.dumps(result, sort_keys=True, ensure_ascii=True,
                                                           separators=(",", ":")).encode()).hexdigest())

    def test_malformed_names_and_wrong_pin(self):
        for branch in ("", True, "../heads/main", "foo/../main", "foo//bar", "/main", "HEAD",
                       "refs/heads/main", "foo.lock", "foo.", "foo@{1}", "main^", "x" * 241, "x/" * 16 + "x"):
            with self.subTest(branch=branch):
                self.error(branch, "MR_COLLAB_GIT_BRANCH")
        self.error("main", "MR_COLLAB_GIT_PIN", pin=self.pin[:12])
        self.error("main", "MR_COLLAB_GIT_BRANCH_PIN", pin="f" * 40)

    def test_no_non_loose_or_indirect_metadata(self):
        refs = self.clone / ".git/refs/heads"
        leaf = refs / "main"
        leaf.unlink()
        (self.clone / ".git/packed-refs").write_text(f"{self.pin} refs/heads/main\n")
        self.error("main", "MR_COLLAB_GIT_BRANCH_REF")
        for body in ("ref: refs/heads/other\n", self.pin + "\n\n", self.pin + " "):
            leaf.write_text(body)
            self.error("main", "MR_COLLAB_GIT_BRANCH_REF")
        leaf.unlink()
        external = self.base / "external"
        external.mkdir()
        (external / "main").write_text(self.pin + "\n")
        leaf.symlink_to(external / "main")
        self.error("main", "MR_COLLAB_GIT_BRANCH_REF")
        leaf.unlink()
        os.link(external / "main", leaf)
        self.error("main", "MR_COLLAB_GIT_BRANCH_REF")
        leaf.unlink()
        os.mkfifo(leaf)
        self.error("main", "MR_COLLAB_GIT_BRANCH_REF")
        (refs / "outer").symlink_to(external)
        self.error("outer/main", "MR_COLLAB_GIT_BRANCH_REF")

    def test_changed_tip_aborts_before_returning_receipt(self):
        ref = self.clone / ".git/refs/heads/main"
        def changed_tip(*args):
            ref.write_text("f" * 40 + "\n")
            return {"kind": "absent"}
        with patch.object(subject, "worktree", side_effect=changed_tip):
            self.error("main", "MR_COLLAB_GIT_BRANCH_PIN")


if __name__ == "__main__":
    unittest.main()
