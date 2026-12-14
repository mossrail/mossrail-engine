"""Real local loose-object clone; no execution/reads of worktree configuration."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"tools"))
from mossrail_collab_git import ReviewError, review

GIT = shutil.which("git")


@unittest.skipUnless(GIT and os.name == "posix", "needs Git fixture builder and POSIX no-follow")
class CollaborationReviewTest(unittest.TestCase):
    def git(self, where, *args):
        return subprocess.check_output([GIT,"-C",where,"-c","core.hooksPath=/dev/null", *args],
                                       env={"PATH":os.defpath,"HOME":str(self.home),"GIT_CONFIG_NOSYSTEM":"1",
                                            "GIT_CONFIG_GLOBAL":os.devnull,"LC_ALL":"C.UTF-8"},
                                       stderr=subprocess.PIPE).decode().strip()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        origin = self.base / "origin"
        origin.mkdir()
        self.git(origin,"init","--object-format=sha1","--initial-branch=main")
        (origin/"docs").mkdir()
        (origin/"docs/cena.txt").write_bytes(b"start\r\n")
        (origin/"keep.txt").write_text("Onça\n")
        (origin/"delete.txt").write_text("delete")
        (origin/"run.sh").write_text("#!/bin/sh\n")
        (origin/"symlink").symlink_to("docs/cena.txt")
        self.git(origin,"add","--","docs","keep.txt","delete.txt","run.sh","symlink")
        self.git(origin,"-c","user.name=Reviewer","-c","user.email=review@example.invalid","commit","-m","Baseline")
        self.pin = self.git(origin,"rev-parse","HEAD")
        self.tree = self.git(origin,"rev-parse","HEAD^{tree}")
        self.clone = self.base/"clone"
        self.git(self.base,"clone","--no-hardlinks",origin,self.clone)

    def test_scoped_delta_and_stable_receipt_without_git_process(self):
        (self.clone/"docs/cena.txt").write_bytes(b"edited\n")
        (self.clone/"delete.txt").unlink()
        (self.clone/"new.txt").write_text("new")
        (self.clone/"run.sh").chmod(0o755)
        gitdir = self.clone/".git"
        # Set configuration to include a path which must never be opened. Do not execute it.
        with (gitdir/"config").open("a") as f:
            f.write("\n[include]\n    path = forbidden-external-config\n[core]\n    fsmonitor = no-executable\n")
        (self.clone/".gitattributes").write_text("*.txt filter=never-run\n")
        metadata = {p:(gitdir/p).read_bytes() for p in ("HEAD","index","config")}
        paths = ["docs/cena.txt","keep.txt","delete.txt","new.txt","run.sh","no.txt"]
        real_open = os.open
        calls = []
        def guard(name,*args,**kwargs):
            if str(name) in ("config","index","HEAD","hooks","alternates",".gitattributes","forbidden-external-config"):
                raise AssertionError(f"forbidden metadata read: {name}")
            calls.append(str(name))
            return real_open(name,*args,**kwargs)
        with patch("os.open",side_effect=guard), patch("subprocess.Popen",side_effect=AssertionError("process execution")):
            report = review(self.clone,self.pin,paths)
            self.assertEqual(report,review(self.clone,self.pin,list(reversed(paths))))
        self.assertTrue(calls)
        self.assertEqual(metadata,{p:(gitdir/p).read_bytes() for p in metadata})
        self.assertTrue(report["ok"])
        self.assertEqual(report["commit_oid"],self.pin)
        self.assertEqual(report["tree_oid"],self.tree)
        changes = {r["path"]:r["change"] for r in report["rows"]}
        self.assertEqual(changes,{"docs/cena.txt":"modified","keep.txt":"unchanged","delete.txt":"deleted",
                                  "new.txt":"added","run.sh":"mode-only","no.txt":"absent"})
        content = next(r for r in report["rows"] if r["path"]=="docs/cena.txt")
        self.assertEqual(content["baseline"]["sha256"],hashlib.sha256(b"start\r\n").hexdigest())
        self.assertNotIn("edited",json.dumps(report))
        digest = report.pop("receipt_sha256")
        self.assertEqual(digest,hashlib.sha256(json.dumps(report,sort_keys=True,ensure_ascii=True,
                                                        separators=(",", ":")).encode()).hexdigest())

    def test_untrusted_paths_and_revspec_are_rejected(self):
        for path in ("../test","/etc/passwd",".git/config","id.pem","google-services.json","docs/.token"):
            with self.subTest(path=path),self.assertRaisesRegex(ReviewError,"Forbidden|prohibited"):
                review(self.clone,self.pin,[path])
        for pin in ("HEAD","main",self.pin+"^",self.pin[:12],"-h"):
            with self.subTest(pin=pin),self.assertRaisesRegex(ReviewError,"pin"):
                review(self.clone,pin,["keep.txt"])

    def test_symlinks_hardlinks_and_non_regular_are_never_followed(self):
        external = self.base/"external.txt"
        external.write_text("cannot appear")
        (self.clone/"new.txt").symlink_to(external)
        os.link(external,self.clone/"same-file.txt")
        os.mkfifo(self.clone/"fifo.txt")
        r = review(self.clone,self.pin,["symlink","new.txt","same-file.txt","fifo.txt"])
        self.assertFalse(r["ok"])
        self.assertTrue(all(x["change"]=="blocked" for x in r["rows"]))
        self.assertNotIn("cannot appear",json.dumps(r))
        self.assertEqual(next(x for x in r["rows"] if x["path"]=="symlink")["worktree"],{"kind":"not-read"})

    def test_external_git_metadata_is_not_followed(self):
        fake = self.base/"linked"
        fake.mkdir()
        (fake/".git").symlink_to(self.clone/".git")
        with self.assertRaises(ReviewError) as err:
            review(fake,self.pin,["keep.txt"])
        self.assertEqual(err.exception.code,"MR_COLLAB_GIT_REPOSITORY")
        (fake/".git").unlink()
        (fake/".git").write_text(f"gitdir: {self.clone}/.git\n")
        with self.assertRaises(ReviewError) as err:
            review(fake,self.pin,["keep.txt"])
        self.assertEqual(err.exception.code,"MR_COLLAB_GIT_REPOSITORY")

    def test_tampered_object_and_missing_packed_object(self):
        obj = self.clone/".git/objects"/self.tree[:2]/self.tree[2:]
        raw = obj.read_bytes()
        obj.write_bytes(zlib.compress(b"tree 0\0"))
        with self.assertRaises(ReviewError) as info:
            review(self.clone,self.pin,["keep.txt"])
        self.assertEqual(info.exception.code,"MR_COLLAB_GIT_OBJECT_CORRUPT")
        obj.write_bytes(raw)
        self.git(self.clone,"gc","--prune=now")
        self.assertTrue(list((self.clone/".git/objects/pack").glob("*.pack")))
        with self.assertRaises(ReviewError) as info:
            review(self.clone,self.pin,["keep.txt"])
        self.assertEqual(info.exception.code,"MR_COLLAB_GIT_OBJECT_UNAVAILABLE")


if __name__ == "__main__":
    unittest.main()
