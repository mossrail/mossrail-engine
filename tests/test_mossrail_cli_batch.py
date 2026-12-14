#!/usr/bin/env python3
"""Verify batch preflight, safe barriers and single real scene CAS."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"tools"))
from mossrail_agent import dispatch
from mossrail_cli_batch import run
from mossrail_document import Fault, Workspace

ENGINE = ROOT/"build/engine"


def row(method, identifier, **params):
    return {"id":identifier,"method":method,"params":params}


def plan(*rows):
    return {"version":1,"steps":list(rows)}


class Batch(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix="mossrail-cli-batch-")
        self.addCleanup(temp.cleanup)
        self.work=Path(temp.name)
        self.source=self.work/"scene.json"
        self.original=b'{"version":1,"nodes":[{"id":"A"},{"id":"B"}]}\n'
        self.source.write_bytes(self.original)
        self.path="scene.json"
        self.revision=hashlib.sha256(self.original).hexdigest()
        self.read=row("scene.inspect","inspection",path=self.path)
        self.edit=row("scene.apply","edit",path=self.path,expected_revision=self.revision,actor="operator",
                      operations=[{"op":"set_local","id":"A","local":{"position":[4,6]}}])
        self.document=plan(self.read,self.edit)

    def direct(self, document, call=dispatch, **kwargs):
        with Workspace(self.work,ENGINE,read_only=not kwargs.get("apply",False)) as workspace:
            return run(document,call,workspace,**kwargs)

    def actual(self, document, *flags):
        (self.work/"plan.json").write_text(json.dumps(document),encoding="utf-8")
        return subprocess.run([str(ROOT/"mossrail"),"--workspace",str(self.work),"--engine",str(ENGINE),
                               "batch","--plan","plan.json",*flags],cwd=ROOT,capture_output=True,text=True,timeout=25)

    def test_actual_read_dry_run_commit_and_stale(self):
        read=self.actual(plan(self.read))
        self.assertEqual(read.returncode,0,read.stderr)
        self.assertEqual(json.loads(read.stdout)["steps"][0]["result"]["revision"],self.revision)
        dry=self.actual(self.document,"--dry-run")
        self.assertEqual(dry.returncode,0,dry.stderr)
        preview=json.loads(dry.stdout)
        self.assertTrue(preview["steps"][1]["result"]["dry_run"])
        self.assertEqual(self.source.read_bytes(),self.original)
        self.assertFalse((self.work/".mossrail").exists())
        written=self.actual(self.document,"--apply")
        self.assertEqual(written.returncode,0,written.stderr)
        report=json.loads(written.stdout)
        tx=report["steps"][1]["result"]
        self.assertRegex(tx["transaction"],r"^[0-9]{20}-[a-f0-9]{16}$")
        self.assertEqual(tx["actor"],"operator")
        self.assertEqual(tx["after"],preview["steps"][1]["result"]["after"])
        self.assertEqual(report["plan_sha256"],preview["plan_sha256"])
        changed=self.source.read_bytes()
        self.assertNotEqual(changed,self.original)
        stale=self.actual(self.document,"--apply")
        self.assertEqual(stale.returncode,3,(stale.stdout,stale.stderr))
        self.assertEqual(json.loads(stale.stdout)["diagnostic"]["code"],"MR_CONFLICT")
        self.assertEqual(self.source.read_bytes(),changed)
        self.assertEqual(self.direct(plan(row("scene.history","h",path=self.path)))["steps"][0]["result"]["total"],1)

    def test_entire_plan_preflight_prevents_even_reads(self):
        def unexpected(*args):
            self.fail("preflight dispatched an invalid batch")
        proposals=[
            (self.document,{},"MR_BATCH_WRITE"),
            (plan(self.edit,self.read),{"apply":True},"MR_BATCH_WRITE"),
            (plan(self.read,row("scene.revert","bad",path=self.path)),{"apply":True},"MR_BATCH_METHOD"),
            (plan(self.read,{**self.edit,"params":{**self.edit["params"],"actor":None}}),{"apply":True},"MR_BATCH_SCHEMA"),
            (plan(self.read,{**self.edit,"params":{**self.edit["params"],"operations":[
                {"op":"set_local","id":"A","local":{"position":[True,0]}}]}}),{"apply":True},"MR_BATCH_SCHEMA"),
            (plan(self.read,row("scene.query","bad",path=self.path,limit=True)),{},"MR_BATCH_SCHEMA"),
        ]
        for document,kwargs,code in proposals:
            with self.subTest(code=code), self.assertRaises(Fault) as result:
                self.direct(document,unexpected,**kwargs)
            self.assertEqual(result.exception.data["code"],code)
        self.assertEqual(self.source.read_bytes(),self.original)

    def test_cancel_and_deadline_between_read_and_write(self):
        def stop_after_read(workspace, method, params):
            self.assertEqual(method,"scene.inspect")
            (self.work/"stop").touch()
            return dispatch(workspace,method,params)
        cancelled=self.direct(self.document,stop_after_read,apply=True,cancel_file="stop")
        self.assertEqual(cancelled["status"],"cancelled")
        self.assertEqual(cancelled["diagnostic"]["code"],"MR_BATCH_CANCELLED")
        self.assertEqual(len(cancelled["steps"]),1)
        os.link(self.work/"stop",self.work/"alias")
        unsafe=self.direct(self.document,apply=True,cancel_file="alias")
        self.assertEqual(unsafe["status"],"failed")
        self.assertEqual(unsafe["diagnostic"]["code"],"MR_BATCH_CANCEL_FILE")
        with patch("mossrail_cli_batch.time.monotonic",side_effect=[0,0,.01]):
            late=self.direct(self.document,apply=True,timeout_ms=2)
        self.assertEqual(late["status"],"timed_out")
        self.assertEqual(late["diagnostic"]["code"],"MR_BATCH_TIMEOUT")
        self.assertEqual(self.source.read_bytes(),self.original)
        self.assertFalse((self.work/".mossrail").exists())

    def test_report_bounds_guard_final_apply(self):
        def huge(workspace,method,params):
            self.assertEqual(method,"scene.inspect")
            return {"value":["π"*32768]*6}
        result=self.direct(self.document,huge,apply=True)
        self.assertEqual(result["status"],"failed")
        self.assertEqual(result["diagnostic"]["code"],"MR_BATCH_LIMIT")
        self.assertEqual(result["steps"][0]["status"],"error")
        self.assertEqual(self.source.read_bytes(),self.original)
        self.assertFalse((self.work/".mossrail").exists())


if __name__=="__main__":
    if len(sys.argv)>1 and not sys.argv[1].startswith("-") and Path(sys.argv[1]).is_file():
        ENGINE=Path(sys.argv.pop(1)).resolve()
    unittest.main()
