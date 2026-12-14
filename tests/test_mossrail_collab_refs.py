"""Verify bare Git CAS against a real, disposable SHA-1 files repository."""
import concurrent.futures
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import test_mossrail_collab_git as fixture
from mossrail_collab_ancestry import verify_fast_forward
from mossrail_collab_git import ReviewError
from mossrail_collab_refs import create, fast_forward, read_tip


@unittest.skipUnless(fixture.GIT and os.name == "posix", "requires Git fixture and no-follow filesystem")
class BareCollaboration(unittest.TestCase):
    git = fixture.CollaborationReviewTest.git

    def setUp(self):
        fixture.CollaborationReviewTest.setUp(self)
        self.repo = self.base / "bare"
        self.git(self.base, "init", "--bare", "--object-format=sha1", "--initial-branch=main", self.repo)
        self.namespace = self.repo / "refs/heads/mossrail"
        self.namespace.mkdir()
        origin = self.base / "origin"
        self.next = self.git(origin, "-c", "user.name=Reviewer", "-c", "user.email=review@example.invalid",
                             "commit-tree", self.tree, "-p", self.pin, "-m", "Follow-up")
        self.other = self.git(origin, "-c", "user.name=Reviewer", "-c", "user.email=review@example.invalid",
                              "commit-tree", self.tree, "-p", self.pin, "-m", "Other work")
        # The fixture intentionally installs verified-object candidates as loose
        # files without configuring remotes or generating packed refs.
        for oid in (self.pin, self.next, self.other, self.tree):
            name = Path(oid[:2]) / oid[2:]
            body = (origin / ".git/objects" / name).read_bytes()
            dest = self.repo / "objects" / name
            dest.parent.mkdir(exist_ok=True)
            dest.write_bytes(body)

    def rejects(self, code, run, *args, **kwargs):
        with self.assertRaises(ReviewError) as caught:
            run(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def advance(self, old, new, *, commit=False, verify=verify_fast_forward):
        return fast_forward(self.repo, "review", old, new, verify_fast_forward=verify, commit=commit)

    def test_preview_cas_and_native_git_reads_same_ref(self):
        metadata = {name:(self.repo/name).read_bytes() for name in ("HEAD","config")}
        with patch("subprocess.Popen", side_effect=AssertionError("Mossrail must not invoke Git")):
            preview = create(self.repo, "review", self.pin)
            self.assertTrue(preview["dry_run"])
            self.assertEqual(preview["ref"], "refs/heads/mossrail/review")
            self.assertEqual(list(self.namespace.iterdir()), [])
            first = create(self.repo, "review", self.pin, commit=True)
            self.assertEqual(first["after"], self.pin)
            self.assertFalse(first["dry_run"])
            self.assertEqual(read_tip(self.repo,"review"), self.pin)
            self.rejects("MR_COLLAB_REF_CONFLICT",create,self.repo,"review",self.pin,commit=True)
            preview = self.advance(self.pin, self.next)
            self.assertEqual(preview["after"], self.next)
            self.assertEqual(read_tip(self.repo,"review"), self.pin)
            done = self.advance(self.pin, self.next,commit=True)
            self.assertEqual(done["before"],self.pin)
            self.assertEqual(done["after"],self.next)
            self.assertTrue(done["changed"])
            self.assertFalse(self.advance(self.next,self.next,commit=True)["changed"])
            self.rejects("MR_COLLAB_REF_CONFLICT",self.advance,self.pin,self.other,commit=True)
            self.rejects("MR_COLLAB_GIT_NOT_FAST_FORWARD",self.advance,self.next,self.other,commit=True)
        self.assertEqual(self.git(self.repo,"rev-parse","refs/heads/mossrail/review"),self.next)
        self.assertEqual(metadata,{name:(self.repo/name).read_bytes() for name in metadata})
        self.assertEqual([p.name for p in self.namespace.iterdir()],["review"])

    def test_one_winner_and_lock_cleanup(self):
        create(self.repo,"review",self.pin,commit=True)
        def try_advance(tip):
            try:
                return self.advance(self.pin,tip,commit=True)["after"]
            except ReviewError as e:
                self.assertIn(e.code,{"MR_COLLAB_REF_BUSY","MR_COLLAB_REF_CONFLICT"})
                return None
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            values = [v for v in executor.map(try_advance,(self.next,self.other)) if v]
        self.assertEqual(len(values),1)
        self.assertEqual(read_tip(self.repo,"review"),values[0])
        self.assertFalse((self.namespace/"review.lock").exists())
        self.assertFalse((self.repo/"logs").exists())

    def test_ref_and_repository_boundaries(self):
        for value in ("a/b", "..", "Foo", "a.lock", "mô", "fake\0", "a.", "x"*81):
            with self.subTest(value=value):
                self.rejects("MR_COLLAB_REF_NAME",create,self.repo,value,self.pin)
        self.rejects("MR_COLLAB_REF_PIN",create,self.repo,"review","0"*40)
        self.rejects("MR_COLLAB_GIT_OBJECT_CORRUPT",create,self.repo,"review",self.tree)
        self.rejects("MR_COLLAB_GIT_OBJECT_UNAVAILABLE",create,self.repo,"review","f"*40)
        self.rejects("MR_COLLAB_REF_REPOSITORY",create,self.clone,"review",self.pin)
        self.rejects("MR_COLLAB_REF_REPOSITORY",create,self.clone/".git","review",self.pin)
        target = self.namespace/"review"
        external = self.base/"secret"
        external.write_text("not a ref")
        target.symlink_to(external)
        self.rejects("MR_COLLAB_REF_DIRECT",create,self.repo,"review",self.pin,commit=True)
        target.unlink()
        target.write_text(self.pin+"\n\0")
        self.rejects("MR_COLLAB_REF_DIRECT",create,self.repo,"review",self.pin,commit=True)
        target.unlink()
        lock = target.with_name("review.lock")
        lock.symlink_to(external)
        self.rejects("MR_COLLAB_REF_BUSY",create,self.repo,"review",self.pin,commit=True)
        self.assertTrue(lock.is_symlink())
        self.assertEqual(external.read_text(),"not a ref")
        lock.unlink()
        config = self.repo/"config"
        config.write_bytes(config.read_bytes()+b"\n[extensions]\n refstorage = reftable\n")
        self.rejects("MR_COLLAB_REF_REPOSITORY",create,self.repo,"review",self.pin,commit=True)

    def test_ambiguous_state_and_failed_verifier_do_not_publish(self):
        create(self.repo,"review",self.pin,commit=True)
        for name in ("packed-refs","reftable","commondir"):
            marker = self.repo/name
            marker.touch()
            self.rejects("MR_COLLAB_REF_REPOSITORY",self.advance,self.pin,self.next,commit=True)
            marker.unlink()
        head = self.repo/"HEAD"
        head.write_text("ref: refs/heads/mossrail/review\n")
        self.rejects("MR_COLLAB_REF_REPOSITORY",self.advance,self.pin,self.next,commit=True)
        head.write_text("ref: refs/heads/main\n")
        self.rejects("MR_COLLAB_REF_ANCESTRY",self.advance,self.pin,self.next,
                     commit=True,verify=lambda *unused: False)
        ref = self.namespace/"review"
        self.assertEqual(ref.read_text(),self.pin+"\n")
        self.assertFalse(ref.with_name("review.lock").exists())


if __name__ == "__main__":
    unittest.main()
