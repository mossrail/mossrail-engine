"""Exercise the actual managed JSON-RPC boundary against a temporary workspace."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
CLI=ROOT/"mossrail"

class ManagedTest(unittest.TestCase):
    def setUp(self):
        holder=tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        home=Path(holder.name)
        self.root=home/"project"
        (self.root/"rooms").mkdir(parents=True)
        (self.root/"rooms-old").mkdir()
        self.scene=self.root/"rooms"/"test.json"
        body=b'{"version":1,"nodes":[{"id":"A"}]}'
        self.scene.write_bytes(body)
        (self.root/"rooms-old"/"test.json").write_bytes(body)
        self.revision=hashlib.sha256(body).hexdigest()
        self.policy=home/"policy.json"
        self.policy.write_text(json.dumps({"schema":"mossrail.access-policy/v1","rules":[{
            "project":"world","actor":"reviewer","tools":["scene.inspect","scene.apply"],
            "directories":["rooms"],"operations":["remove","set_local"]}]}))
        self.base=[str(CLI),"--workspace",str(self.root),"--project-id","world","--session-actor","reviewer"]

    def call(self,method,params,opts=()):
        request={"jsonrpc":"2.0","id":1,"method":method,"params":params}
        proc=subprocess.run([*self.base,"--access-policy",str(self.policy),"rpc",*opts],
                            input=json.dumps(request)+"\n",capture_output=True,text=True,timeout=12)
        self.assertEqual(proc.returncode,0,proc.stderr)
        return json.loads(proc.stdout)

    def test_authorizes_exact_directory_and_tool(self):
        self.assertEqual(self.call("scene.inspect",{"path":"rooms/test.json"})["result"]["nodes"],1)
        err=self.call("scene.inspect",{"path":"rooms-old/test.json"})["error"]["data"]
        self.assertTrue(err["code"].startswith("MR_POLICY_"))
        self.assertIn("error",self.call("scene.query",{"path":"rooms/test.json"}))

    def test_destructive_write_blocked_even_in_write_mode(self):
        args={"path":"rooms/test.json","expected_revision":self.revision,"operations":[{"op":"remove","id":"A"}]}
        verdict=self.call("scene.apply",args,("--allow-write",))
        self.assertEqual(verdict["error"]["data"]["code"],"MR_POLICY_APPROVAL")
        self.assertEqual(hashlib.sha256(self.scene.read_bytes()).hexdigest(),self.revision)
        self.assertIn("result",self.call("scene.apply",{**args,"dry_run":True}))
        self.assertEqual(hashlib.sha256(self.scene.read_bytes()).hexdigest(),self.revision)
        self.assertEqual(self.call("scene.apply",{**args,"actor":"impersonator","dry_run":True})["error"]["data"]["code"],"MR_POLICY_ACTOR")

    def test_project_cannot_supply_policy(self):
        inside=self.root/"policy.json"
        inside.write_bytes(self.policy.read_bytes())
        p=subprocess.run([*self.base,"--access-policy",str(inside),"rpc"],input="",text=True,capture_output=True,timeout=10)
        self.assertEqual(p.returncode,2)
        self.assertIn("MR_POLICY_FILE",p.stderr)

if __name__=="__main__":unittest.main()
