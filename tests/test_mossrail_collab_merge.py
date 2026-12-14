#!/usr/bin/env python3
"""Exercise the local merge-plan CLI on real, disposable bare SHA-1 histories."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BRANCH = "review"
PRIVATE = b"raw scene contents must not appear in the receipt"


class MergePlanCLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="mossrail-merge-plan-")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.bare = self.home / "bare"
        self.bare.mkdir()
        self.env = {
            "PATH": os.environ["PATH"], "HOME": str(self.home),
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_INDEX_FILE": str(self.home / "fixture-index"),
            "GIT_AUTHOR_NAME": "Fixture", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
            "GIT_COMMITTER_NAME": "Fixture", "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        }
        self.git("init", "-q", "--bare", "--object-format=sha1")
        self.base_files = {
            "rooms/local.json": b"local old",
            "rooms/incoming.json": b"incoming old",
            "rooms/both.json": b"both old",
            "rooms/remove.json": b"remove old",
            "rooms/stable.json": PRIVATE,
        }
        self.base_files["rooms/mode.json"] = b"mode stable content"
        self.base = self.commit(self.base_files, "base with mode fixture")
        both = b"both new"
        self.local_files = {**self.base_files, "rooms/local.json": b"local new",
                            "rooms/both.json": both, "rooms/add.json": b"addition",
                            "rooms/mode.json": ("100755", self.base_files["rooms/mode.json"])}
        self.incoming_files = {**self.base_files, "rooms/incoming.json": b"incoming new",
                               "rooms/both.json": both}
        del self.incoming_files["rooms/remove.json"]
        self.local = self.commit(self.local_files, "local", self.base)
        self.incoming = self.commit(self.incoming_files, "incoming", self.base)
        self.git("update-ref", "refs/heads/mossrail/" + BRANCH, self.local)

    def git(self, *argv, data=None):
        return subprocess.run(("git", *argv), cwd=self.bare, env=self.env, input=data,
                              timeout=10, capture_output=True, check=True).stdout.decode().strip()

    def commit(self, files, title, *parents):
        self.git("read-tree", "--empty")
        for path, entry in sorted(files.items()):
            mode, body = entry if isinstance(entry, tuple) else ("100644", entry)
            blob = self.git("hash-object", "-w", "--stdin", data=body)
            self.git("update-index", "--add", "--cacheinfo", mode, blob, path)
        tree = self.git("write-tree")
        return self.git("commit-tree", tree, "-m", title,
                        *(x for parent in parents for x in ("-p", parent)))

    def snapshot(self):
        return {p.relative_to(self.bare).as_posix(): (p.stat().st_mode,
                  None if p.is_dir() else hashlib.sha256(p.read_bytes()).hexdigest())
                for p in self.bare.rglob("*")}

    def cli(self, paths, *, base=None, local=None, incoming=None, branch=BRANCH):
        request = [str(ROOT / "mossrail"), "--workspace", str(self.bare), "collab", "merge-plan",
                   "--branch", branch, "--base", base or self.base, "--local", local or self.local,
                   "--incoming", incoming or self.incoming,
                   *(x for path in paths for x in ("--path", path))]
        snapshot = self.snapshot()
        proc = subprocess.run(request, cwd=ROOT, timeout=15, capture_output=True, text=True)
        self.assertEqual(self.snapshot(), snapshot, "Planner changed bare repo contents or modes.")
        self.assertNotIn(PRIVATE.decode(), proc.stdout + proc.stderr)
        return proc

    def plan(self, paths, **kwargs):
        p = self.cli(paths, **kwargs)
        self.assertNotEqual(p.stdout, "", p.stderr)
        self.assertEqual(p.stderr, "")
        plan = json.loads(p.stdout)
        self.assertEqual(plan["schema"], "mossrail.collab-merge-plan/v1")
        self.assertEqual(plan["ref"], "refs/heads/mossrail/" + BRANCH)
        self.assertEqual(plan["base_oid"], kwargs.get("base", self.base))
        self.assertEqual(plan["local_oid"], kwargs.get("local", self.local))
        self.assertEqual(plan["incoming_oid"], kwargs.get("incoming", self.incoming))
        self.assertEqual([row["path"] for row in plan["rows"]], sorted(paths))
        body = {k: v for k, v in plan.items() if k != "plan_sha256"}
        canonical = json.dumps(body, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
        self.assertEqual(plan["plan_sha256"], hashlib.sha256(canonical).hexdigest())
        return plan

    def deny(self, paths, *, code=None, **kwargs):
        p = self.cli(paths, **kwargs)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(p.stdout, "")
        diagnostic = json.loads(p.stderr)["diagnostics"][0]
        if code is not None:
            self.assertEqual(diagnostic["code"], code)
        return diagnostic

    def test_disjoint_add_delete_modify_and_identical_changes(self):
        paths = ["rooms/local.json", "rooms/incoming.json", "rooms/both.json",
                 "rooms/remove.json", "rooms/stable.json", "rooms/add.json", "rooms/mode.json"]
        plan = self.plan(paths)
        self.assertEqual(self.plan(list(reversed(paths))), plan)
        narrowed = self.plan(paths[:1])
        self.assertNotEqual(narrowed["plan_sha256"], plan["plan_sha256"])
        self.assertEqual(set(plan), {"schema", "ref", "base_oid", "local_oid", "incoming_oid",
                                     "rows", "conflicts", "blocked", "plan_sha256"})
        self.assertEqual((plan["conflicts"], plan["blocked"]), (0, 0))
        rows = {row["path"]: row for row in plan["rows"]}
        self.assertEqual({p: row["decision"] for p, row in rows.items()}, {
            "rooms/add.json": "local-only",
            "rooms/both.json": "same-change",
            "rooms/incoming.json": "incoming-only",
            "rooms/local.json": "local-only",
            "rooms/mode.json": "local-only",
            "rooms/remove.json": "incoming-only",
            "rooms/stable.json": "unchanged",
        })
        self.assertEqual(rows["rooms/add.json"]["base"], {"kind": "absent"})
        self.assertEqual(rows["rooms/add.json"]["base"], rows["rooms/add.json"]["incoming"])
        mode = rows["rooms/mode.json"]
        self.assertEqual((mode["base"]["kind"], mode["local"]["kind"]), ("file", "executable"))
        self.assertEqual(mode["base"]["git_blob_sha1"], mode["local"]["git_blob_sha1"])
        self.assertEqual(set(mode["local"]), {"kind", "sha256", "git_blob_sha1", "bytes"})
        self.assertEqual(mode["local"]["sha256"], hashlib.sha256(self.base_files["rooms/mode.json"]).hexdigest())
        self.assertEqual(mode["local"]["bytes"], len(self.base_files["rooms/mode.json"]))
        self.assertNotEqual(rows["rooms/add.json"]["base"], rows["rooms/add.json"]["local"])
        self.assertEqual(rows["rooms/both.json"]["local"], rows["rooms/both.json"]["incoming"])
        self.assertNotEqual(rows["rooms/both.json"]["local"], rows["rooms/both.json"]["base"])
        self.assertEqual(rows["rooms/remove.json"]["base"], rows["rooms/remove.json"]["local"])
        self.assertNotEqual(rows["rooms/remove.json"]["base"], rows["rooms/remove.json"]["incoming"])

    def test_divergent_same_path_and_unsupported_entry(self):
        conflicting = "rooms/local.json"
        unsupported = "rooms/link.json"
        incoming = self.commit({**self.incoming_files, conflicting: b"incoming edits same path",
                                unsupported: ("120000", b"stable.json")}, "other", self.base)
        plan = self.plan([unsupported, conflicting], incoming=incoming)
        rows = {row["path"]: row for row in plan["rows"]}
        self.assertEqual(rows[conflicting]["decision"], "conflict")
        self.assertEqual(rows[unsupported]["decision"], "blocked")
        self.assertEqual(rows[unsupported]["incoming"], {"kind": "symlink", "status": "unsupported-mode"})
        self.assertEqual((plan["conflicts"], plan["blocked"]), (1, 1))

    def test_scope_and_provenance_refuse_invalid_plans(self):
        for paths in (["../rooms/local.json"], [".git/config"], ["rooms/local.json"] * 2):
            with self.subTest(paths=paths):
                self.deny(paths, code="MR_COLLAB_GIT_SCOPE")
        self.deny(["rooms/local.json"], branch="unknown", code="MR_COLLAB_REF_CONFLICT")
        self.deny(["rooms/local.json"], branch="mossrail/review", code="MR_COLLAB_REF_NAME")
        self.deny(["rooms/local.json"], local=self.incoming, code="MR_COLLAB_REF_CONFLICT")
        self.deny(["rooms/local.json"], base=self.local, code="MR_COLLAB_GIT_NOT_FAST_FORWARD")
        self.deny(["rooms/local.json"], incoming="0"*40, code="MR_COLLAB_REF_PIN")
        self.deny(["rooms/local.json"], incoming="9"*40, code="MR_COLLAB_GIT_OBJECT_UNAVAILABLE")


if __name__ == "__main__":
    unittest.main()
