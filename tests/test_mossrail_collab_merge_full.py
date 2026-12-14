#!/usr/bin/env python3
"""Prove whole-tree verification, unlike explicit-path-only verification, fails closed."""
import hashlib
import json
import subprocess
import unittest

import test_mossrail_collab_merge as fixture


def canonical_hash(report):
    return hashlib.sha256(json.dumps(report, ensure_ascii=True, sort_keys=True,
                                     separators=(",", ":")).encode("ascii")).hexdigest()


class FullTreeCLI(unittest.TestCase):
    def setUp(self):
        self.repo = fixture.MergePlanCLI()
        self.addCleanup(self.repo.doCleanups)
        self.repo.setUp()
        self.changed = {
            "rooms/local.json", "rooms/incoming.json", "rooms/both.json", "rooms/remove.json",
            "rooms/add.json", "rooms/mode.json",
        }
        # Introduce one true overlap on an already reviewed path to exercise
        # an explicit whole-file resolution as well as uncontested changes.
        self.conflict = "rooms/local.json"
        self.remote = {**self.repo.incoming_files, self.conflict: b"the competing incoming version"}
        self.incoming = self.repo.commit(self.remote, "incoming overlap", self.repo.base)
        self.choice = self.conflict+"=incoming"
        self.expected = {**self.repo.local_files,
                         self.conflict: self.remote[self.conflict],
                         "rooms/incoming.json": self.remote["rooms/incoming.json"]}
        del self.expected["rooms/remove.json"]
        self.good = self.candidate(self.expected)

    def candidate(self, contents, incoming=None):
        return self.repo.commit(contents, "externally prepared two-parent merge",
                                self.repo.local, incoming or self.incoming)

    def verify(self, candidate, *, paths=None, incoming=None, resolutions=None,
               whole=True, error=None):
        paths = sorted(self.changed if paths is None else paths)
        incoming = incoming or self.incoming
        if resolutions is None:
            resolutions = [self.choice]
        plan = self.repo.plan(paths, incoming=incoming)
        snapshot = self.repo.snapshot()
        args = [str(fixture.ROOT/"mossrail"), "--workspace", str(self.repo.bare),
                "collab", "merge-verify", "--branch", fixture.BRANCH,
                "--base", self.repo.base, "--local", self.repo.local, "--incoming", incoming,
                "--candidate", candidate, "--plan", plan["plan_sha256"],
                *(j for p in paths for j in ("--path", p)),
                *(j for res in resolutions for j in ("--resolve", res))]
        if whole:
            args.append("--whole-tree")
        p = subprocess.run(args, cwd=fixture.ROOT, capture_output=True, text=True, timeout=20)
        self.assertEqual(self.repo.snapshot(), snapshot, "Verification changed the bare repo.")
        self.assertNotIn(fixture.PRIVATE.decode(), p.stdout+p.stderr)
        if error is not None:
            self.assertNotEqual(p.returncode, 0, p.stdout)
            self.assertEqual(p.stdout, "")
            self.assertEqual(json.loads(p.stderr)["diagnostics"][0]["code"], error, p.stderr)
            return None
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stderr, "")
        parsed = json.loads(p.stdout)
        claim = parsed["verification_sha256"]
        self.assertEqual(claim, canonical_hash({k:v for k,v in parsed.items() if k!="verification_sha256"}))
        self.assertEqual(parsed["candidate_oid"], candidate)
        self.assertEqual(parsed["plan_sha256"], plan["plan_sha256"])
        return parsed

    def test_accepts_exact_candidate_and_only_reads(self):
        receipt = self.verify(self.good)
        self.assertEqual(receipt["schema"], "mossrail.collab-merge-full-verification/v1")
        self.assertEqual(receipt["scope"], "whole-tree")
        self.assertEqual(receipt["changed_paths"], len(self.changed))
        self.assertEqual(receipt["reviewed_paths"], len(self.changed))
        self.assertEqual(receipt["candidate_files"], len(self.expected))
        self.assertEqual((receipt["base_oid"],receipt["local_oid"],receipt["incoming_oid"]),
                         (self.repo.base,self.repo.local,self.incoming))
        rows = {r["path"]:r for r in receipt["rows"]}
        self.assertEqual(rows[self.conflict]["selected"], "incoming")
        self.assertEqual(rows["rooms/mode.json"]["kind"], "executable")
        self.assertEqual(rows["rooms/remove.json"]["kind"], "absent")
        self.assertNotIn("rooms/stable.json",rows)
        self.assertEqual(self.verify(self.good),receipt)
        self.assertEqual(self.repo.git("rev-parse","refs/heads/mossrail/"+fixture.BRANCH),self.repo.local)

    def test_rejects_omitted_local_or_incoming_scope(self):
        for path in ("rooms/add.json", "rooms/incoming.json", "rooms/mode.json",
                     "rooms/remove.json", "rooms/both.json"):
            with self.subTest(path=path):
                restricted = self.changed-{path}
                # The same candidate and same reviewed digest are accepted by
                # the explicit-paths command, but do not prove a complete tree.
                self.assertEqual(self.verify(self.good,paths=restricted,whole=False)["scope"],
                                 "explicit-paths-only")
                self.verify(self.good,paths=restricted,error="MR_COLLAB_MERGE_SCOPE")

    def test_rejects_candidate_extras_and_untouched_paths_modified_or_missing(self):
        for alternative in (
            {**self.expected, "outside-not-in-plan.txt": b"unexpected"},
            {**self.expected, "rooms/stable.json": b"unreviewed replacement"},
            {**self.expected, "rooms/stable.json": ("100755", fixture.PRIVATE)},
            {p:v for p,v in self.expected.items() if p!="rooms/stable.json"},
        ):
            with self.subTest(alternative=alternative.keys()):
                candidate = self.candidate(alternative)
                self.assertEqual(self.verify(candidate,whole=False)["scope"],"explicit-paths-only")
                self.verify(candidate,error="MR_COLLAB_MERGE_TREE")

    def test_rejects_unsupported_entries_outside_explicit_paths(self):
        odd = self.repo.commit({**self.remote,"rooms/unreviewed-link.json":("120000",b"stable.json")},
                               "incoming symlink",self.repo.base)
        candidate = self.candidate(self.expected,incoming=odd)
        self.assertEqual(self.verify(candidate,incoming=odd,whole=False)["scope"],"explicit-paths-only")
        self.verify(candidate,incoming=odd,error="MR_COLLAB_GIT_TREE_UNSUPPORTED")
        case_alias = self.candidate({**self.expected,"rooms/STABLE.json":b"ambiguous sibling"})
        self.assertEqual(self.verify(case_alias,whole=False)["scope"],"explicit-paths-only")
        self.verify(case_alias,error="MR_COLLAB_GIT_TREE_UNSUPPORTED")


if __name__=="__main__":
    unittest.main()
