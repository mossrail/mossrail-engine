#!/usr/bin/env python3
"""Exercise real approval-policy verification and durable process-shared consumption."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from mossrail_access_policy import AccessPolicy, AccessPolicyError, canonical, seal_approval  # noqa: E402
from mossrail_approval_inbox import ApprovalInbox, InboxError, receipt_filename  # noqa: E402

KEY=bytes(range(32))
ACTOR="approved-editor"
PROJECT="demo"
METHOD="scene.apply"
PARAMS={"path":"rooms/a.json","expected_revision":"a"*64,"operations":[{"op":"remove","id":"broken"}]}
STAMP=10_000
NONCE="68"*16
NAME=receipt_filename(PROJECT,ACTOR,METHOD,PARAMS)


def fixture_clock():
    return STAMP + 1


def approved_policy():
    return AccessPolicy.from_document({"schema":"mossrail.access-policy/v1","rules":[{
        "project":PROJECT,"actor":ACTOR,"tools":[METHOD],"directories":["rooms"],"operations":["remove"]
    }]})


def receipt(nonce=NONCE):
    return seal_approval(KEY,project=PROJECT,actor=ACTOR,method=METHOD,params=PARAMS,
                         expires_at=STAMP+60,nonce=nonce,now=STAMP)


def provision(root, entry):
    location=root/"receipts"/NAME
    location.write_bytes(canonical(entry))
    location.chmod(0o600)
    return location


def authorize(entry):
    return approved_policy().authorize(METHOD,PARAMS,project=PROJECT,actor=ACTOR,write_session=True,
                                       receipt=entry.receipt,approval_key=KEY,consume=entry.consume,now=STAMP+1)


def child(root):
    with ApprovalInbox(root, clock=fixture_clock) as inbox:
        entry=inbox.lookup(PROJECT,ACTOR,METHOD,PARAMS)
        print("ready",flush=True)
        sys.stdin.readline()
        try:
            assert authorize(entry)["approval_consumed"] is True
            print("accepted")
        except AccessPolicyError as e:
            print(e.code)


class ApprovalStorageTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="mossrail-approval-inbox-")
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        for name in ("receipts","used"):
            (self.root/name).mkdir(mode=0o700)
        self.entry=provision(self.root,receipt())

    def lookup(self,inbox):
        return inbox.lookup(PROJECT,ACTOR,METHOD,PARAMS)

    def test_exact_request_and_one_use(self):
        with ApprovalInbox(self.root, clock=fixture_clock) as inbox:
            wrong={"path":"rooms/b.json",**{k:v for k,v in PARAMS.items() if k!="path"}}
            out=inbox.lookup(PROJECT,ACTOR,METHOD,wrong)
            self.assertIsNone(out)
            self.assertIsNone(inbox.lookup(PROJECT,"other",METHOD,PARAMS))
            found=self.lookup(inbox)
            data=found.receipt
            data["nonce"]="0"*32
            self.assertFalse(found.consume("0"*32))
            self.assertTrue(authorize(found)["approval_consumed"])
            with self.assertRaises(AccessPolicyError) as result:
                authorize(found)
            self.assertEqual(result.exception.code,"MR_POLICY_APPROVAL_REPLAY")
        self.assertEqual(list((self.root/"used").iterdir()),[self.root/"used"/(NONCE+".used")])
        with self.assertRaises(InboxError) as closed:
            found.consume(NONCE)
        self.assertEqual(closed.exception.code,"MR_APPROVAL_INBOX_STATE")

    def test_concurrent_processes_and_session_restart(self):
        processes=[]
        try:
            for _ in range(5):
                p=subprocess.Popen([sys.executable,__file__,"--child",str(self.root)],stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
                processes.append(p)
            for p in processes:
                self.assertEqual("ready",p.stdout.readline().strip())
            for p in processes:
                p.stdin.write("\n")
                p.stdin.flush()
            responses=[]
            for p in processes:
                out,stderr=p.communicate(timeout=8)
                self.assertEqual((p.returncode,stderr),(0,""))
                responses.append(out.strip())
            self.assertEqual(responses.count("accepted"),1)
            self.assertEqual(responses.count("MR_POLICY_APPROVAL_REPLAY"),4)
        finally:
            for p in processes:
                if p.poll() is None:
                    p.kill()
                    p.communicate(timeout=4)
        with ApprovalInbox(self.root, clock=fixture_clock) as restarted:
            self.assertFalse(self.lookup(restarted).consume(NONCE))

    def test_changed_receipt_and_signature_policy(self):
        with ApprovalInbox(self.root, clock=fixture_clock) as inbox:
            first=self.lookup(inbox)
            self.entry.unlink()
            self.assertFalse(first.consume(NONCE))
            provision(self.root,receipt("90"*16))
            self.assertFalse(first.consume(NONCE))
            self.assertEqual(list((self.root/"used").iterdir()),[])
            invalid=receipt("90"*16)
            invalid["hmac_sha256"]="0"*64
            provision(self.root,invalid)
            with self.assertRaises(AccessPolicyError) as signature:
                authorize(self.lookup(inbox))
            self.assertEqual(signature.exception.code,"MR_POLICY_APPROVAL")
            self.assertEqual(list((self.root/"used").iterdir()),[])

    def test_durability_failure_burns_nonce_fail_closed(self):
        with ApprovalInbox(self.root, clock=fixture_clock) as inbox:
            entry=self.lookup(inbox)
            with patch("mossrail_approval_inbox.os.fsync", side_effect=OSError("controlled sync failure")):
                with self.assertRaises(InboxError) as failed:
                    entry.consume(NONCE)
            self.assertEqual(failed.exception.code,"MR_APPROVAL_INBOX_COMMIT")
            self.assertFalse(entry.consume(NONCE))

    def test_directory_replacement_refuses_existing_approval(self):
        with ApprovalInbox(self.root, clock=fixture_clock) as inbox:
            from_prior_store=self.lookup(inbox)
            (self.root/"used").rename(self.root/"old-used")
            (self.root/"used").mkdir(mode=0o700)
            with self.assertRaises(InboxError) as moved:
                from_prior_store.consume(NONCE)
            self.assertEqual(moved.exception.code,"MR_APPROVAL_INBOX_UNSAFE")
            self.assertEqual(list((self.root/"used").iterdir()),[])
            self.assertEqual(list((self.root/"old-used").iterdir()),[])

    def test_permission_and_shape_failures(self):
        with ApprovalInbox(self.root, clock=fixture_clock) as inbox:
            self.entry.chmod(0o644)
            with self.assertRaises(InboxError) as bad:
                self.lookup(inbox)
            self.assertEqual(bad.exception.code,"MR_APPROVAL_INBOX_UNSAFE")
            self.entry.chmod(0o600)
            self.entry.write_bytes(b" "*4097)
            with self.assertRaises(InboxError) as bad:
                self.lookup(inbox)
            self.assertEqual(bad.exception.code,"MR_APPROVAL_INBOX_LIMIT")
            self.entry.write_text('{"nonce":"a","nonce":"b"}')
            with self.assertRaises(InboxError) as bad:
                self.lookup(inbox)
            self.assertEqual(bad.exception.code,"MR_APPROVAL_INBOX_INVALID")
            provision(self.root,receipt())
            other=self.root/"another.json"
            self.entry.rename(other)
            self.entry.symlink_to(other)
            with self.assertRaises(InboxError) as bad:
                self.lookup(inbox)
            self.assertEqual(bad.exception.code,"MR_APPROVAL_INBOX_UNSAFE")
            self.entry.unlink()
            os.link(other,self.entry)
            with self.assertRaises(InboxError) as bad:
                self.lookup(inbox)
            self.assertEqual(bad.exception.code,"MR_APPROVAL_INBOX_UNSAFE")
        (self.root/"used").chmod(0o755)
        with self.assertRaises(InboxError) as bad:
            with ApprovalInbox(self.root, clock=fixture_clock):
                pass
        self.assertEqual(bad.exception.code,"MR_APPROVAL_INBOX_UNSAFE")


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--child":
        child(Path(sys.argv[2]))
    else:
        unittest.main()
