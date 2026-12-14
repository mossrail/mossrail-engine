"""Exercise the installed launcher rather than directly importing the CLI internals."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path(sys.argv.pop(1)).resolve() if len(sys.argv)>1 else ROOT/"build/engine"
SCENE=ROOT/"demos/scene-visual/clareira.json"
RECIPE=Path("fixtures/production-cycle/ronda-neon.json")


def digest(data):
    return hashlib.sha256(data).hexdigest()


class CliSurface(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home=Path(temp.name)
        self.root=self.home/"work"
        self.root.mkdir()
        self.scene=self.root/"clareira.json"
        self.data=SCENE.read_bytes()
        self.scene.write_bytes(self.data)
        self.revision=digest(self.data)

    def cli(self,*args,ok=True):
        proc=subprocess.run([ROOT/"mossrail","--workspace",self.root,"--engine",ENGINE,*map(str,args)],
                            cwd=self.root,stdin=subprocess.DEVNULL,capture_output=True,timeout=45)
        self.assertEqual(ok,proc.returncode==0,(proc.stdout,proc.stderr))
        return proc

    def get(self,*args,ok=True):
        proc=self.cli(*args,ok=ok)
        return json.loads(proc.stdout or proc.stderr)

    def write(self,name,doc):
        path=self.root/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(doc,ensure_ascii=False),encoding="utf8")
        return name

    def batch(self,steps,*args,ok=True):
        name=self.write("steps.json",{"version":1,"steps":steps})
        return self.cli("batch","--plan",name,*args,ok=ok)

    def inspect_step(self,identity="check"):
        return {"id":identity,"method":"scene.validate","params":{"path":self.scene.name}}

    def apply_step(self):
        return {"id":"move-actor","method":"scene.apply","params":{"path":self.scene.name,
                "expected_revision":self.revision,"actor":"ci-operator","operations":[
                    {"op":"set_local","id":"Batedora","local":{"position":[319,174]}}
                ]}}

    def test_typed_discovery_routes_an_actual_png_and_material(self):
        tools=self.get("tool","list")
        for tool in ("asset.png.inspect","material.grade.validate","build.cycle","export.replay","package.portable"):
            self.assertIn(tool,json.dumps(tools))
        tool="asset.png.inspect"
        schema=self.get("tool","schema",tool)
        self.assertIn("path",json.dumps(schema))
        image=self.root/"approved.png"
        shutil.copyfile(ROOT/"docs/evidence/scene-visual-clareira.png",image)
        path=self.write("request.json",{"path":image.name})
        report=self.get("tool","run",tool,"--request",path)
        self.assertEqual("mossrail.tool-result/v1",report["schema"])
        self.assertEqual(tool,report["tool"])
        self.assertIn(digest(image.read_bytes()),json.dumps(report["result"]))
        self.assertIn("480",json.dumps(report["result"]))
        self.assertIn("270",json.dumps(report["result"]))
        grade=self.write("grade.json",{"outputs":{"strength_ppm":150000,"saturation_pct":100,
                                                   "contrast_pct":100,"r":245,"g":235,"b":212}})
        result=self.get("tool","run","material.grade.validate","--request",grade)
        self.assertEqual("material.grade.validate",result["tool"])
        self.assertIn("150000",json.dumps(result["result"]))
        forbidden=self.get("tool","run","build.cycle","--request",grade,ok=False)
        self.assertIn("MR_TOOL_DELEGATE",json.dumps(forbidden))
        self.assertEqual(self.data,self.scene.read_bytes())

    def test_batch_modes_revision_idempotence_history_and_revert(self):
        plan=[self.inspect_step(),self.apply_step()]
        default=self.batch(plan,ok=False)
        self.assertEqual(2,default.returncode)
        self.assertIn(b"MR_BATCH_WRITE",default.stdout+default.stderr)
        pre=json.loads(self.batch(plan,"--dry-run").stdout)
        self.assertEqual("mossrail.cli-batch-report/v1",pre["schema"])
        self.assertEqual("completed",pre["status"])
        self.assertTrue(pre["ok"])
        self.assertTrue(pre["dry_run"])
        self.assertEqual(["ok","ok"],[row["status"] for row in pre["steps"]])
        planned=pre["steps"][1]["result"]
        self.assertTrue(planned["changed"])
        self.assertEqual(self.data,self.scene.read_bytes())
        self.assertFalse((self.root/".mossrail").exists())
        commit=json.loads(self.batch(plan,"--apply").stdout)
        applied=commit["steps"][1]["result"]
        self.assertEqual(planned["after"],applied["after"])
        self.assertEqual(applied["after"],digest(self.scene.read_bytes()))
        self.assertNotEqual(self.revision,applied["after"])
        stale=self.batch(plan,"--apply",ok=False)
        self.assertEqual(3,stale.returncode)
        reject=json.loads(stale.stdout or stale.stderr)
        self.assertIn("MR_CONFLICT",json.dumps(reject))
        self.assertEqual(applied["after"],digest(self.scene.read_bytes()))
        refreshed=self.apply_step()
        refreshed["params"]["expected_revision"]=applied["after"]
        repeat=json.loads(self.batch([refreshed],"--apply").stdout)
        self.assertFalse(repeat["steps"][0]["result"]["changed"])
        self.assertEqual(applied["after"],digest(self.scene.read_bytes()))
        history=self.get("scene","history",self.scene.name)
        self.assertIn(applied["transaction"],json.dumps(history))
        self.assertIn("ci-operator",json.dumps(history))
        self.assertEqual(1,json.dumps(history).count(applied["transaction"]))
        restored=self.get("scene","revert",self.scene.name,applied["transaction"],
                          "--expected-revision",applied["after"])
        self.assertEqual(self.revision,restored["after"])
        self.assertEqual(self.data,self.scene.read_bytes())

    def test_batch_renderings_cancellation_and_deadline_no_write(self):
        steps=[self.inspect_step()]
        default=json.loads(self.batch(steps).stdout)
        explicit=json.loads(self.batch(steps,"--format","json").stdout)
        self.assertEqual(default,explicit)
        jsonl=[json.loads(line) for line in self.batch(steps,"--format","jsonl").stdout.splitlines()]
        self.assertEqual(["header","step","summary"],[line["type"] for line in jsonl])
        self.assertEqual("scene.validate",jsonl[1]["step"]["method"])
        self.assertEqual({"steps":1,"succeeded":1,"failed":0},jsonl[2]["summary"])
        text=self.batch(steps,"--format","text").stdout.decode()
        self.assertIn("check",text)
        quiet=self.batch(steps,"--quiet")
        self.assertFalse(quiet.stderr)
        quiet_doc=json.loads(quiet.stdout)
        self.assertTrue(quiet_doc["ok"])
        self.assertNotIn("steps",quiet_doc)
        self.assertEqual({"steps":1,"succeeded":1,"failed":0},quiet_doc["summary"])
        marker=self.root/"cancel"
        marker.touch()
        plan=steps+[self.apply_step()]
        stop=self.batch(plan,"--apply","--cancel-file",marker.name,ok=False)
        self.assertEqual(130,stop.returncode)
        result=json.loads(stop.stdout or stop.stderr)
        self.assertEqual("cancelled",result["status"])
        self.assertEqual([],result["steps"])
        self.assertIn("MR_BATCH_CANCELLED",json.dumps(result))
        expired=self.batch([self.inspect_step("check-"+str(i)) for i in range(12)]+[self.apply_step()],
                           "--apply","--timeout-ms","1",ok=False)
        self.assertEqual(124,expired.returncode)
        result=json.loads(expired.stdout or expired.stderr)
        self.assertEqual("timed_out",result["status"])
        self.assertEqual(self.data,self.scene.read_bytes())
        self.assertFalse((self.root/".mossrail").exists())

    def test_completion_is_static_when_sourced(self):
        marker=self.home/"called"
        fake=self.home/"mossrail"
        fake.write_text('#!/bin/sh\nprintf invoked > "$CLI_MARKER"\n',encoding="utf8")
        fake.chmod(0o755)
        controls={**os.environ,"PATH":str(self.home)+os.pathsep+os.environ["PATH"],"CLI_MARKER":str(marker)}
        for shell in ("bash","zsh"):
            completion=self.cli("completion",shell).stdout
            self.assertIn(b"mossrail",completion)
            self.assertIn(b"tool",completion)
            self.assertIn(b"batch",completion)
            self.assertEqual(completion,self.cli("completion",shell).stdout)
            if shell=="bash":
                script=self.home/"generated.bash"
                script.write_bytes(completion)
                result=subprocess.run(["bash","--noprofile","--norc","-c",'source "$1"; complete -p mossrail',
                                       "bash",script],env=controls,capture_output=True,timeout=10)
                self.assertEqual(0,result.returncode,result.stderr)
                self.assertIn(b"mossrail",result.stdout)
        self.assertFalse(marker.exists())
        self.assertEqual(self.data,self.scene.read_bytes())

    def test_advertised_build_handoff_yields_actual_verified_local_export(self):
        reference=self.get("tool","schema","build.cycle")
        self.assertIn("cycle",json.dumps(reference))
        recipe=self.root/RECIPE
        recipe.parent.mkdir(parents=True)
        shutil.copyfile(ROOT/RECIPE,recipe)
        source=Path(json.loads(recipe.read_bytes())["source"])
        shutil.copytree(ROOT/source,self.root/source)
        review=self.get("cycle","review","--recipe",RECIPE)
        self.assertTrue(review["runtime"]["after"]["goal"])
        expected=review["package"]["sha256"]
        artifact=self.home/"candidate.tar.gz"
        delivered=self.get("cycle","export","--recipe",RECIPE,"--approve-sha",expected,"--out",artifact)
        self.assertEqual(expected,digest(artifact.read_bytes()))
        self.assertFalse(delivered["receipt"]["distributed_to_network"])
        self.assertEqual((ROOT/source/"project.json").read_bytes(),(self.root/source/"project.json").read_bytes())


if __name__=="__main__":
    unittest.main()
