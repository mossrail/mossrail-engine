"""Exercise the actual save CLI and full native checkpoint transport."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path(sys.argv.pop(1)).resolve() if len(sys.argv)>1 else ROOT/"build/engine"
DEMO=ROOT/"demos/portable/ronda-neon"
CLI=ROOT/"tools/mossrail_save.py"
sys.path.insert(0,str(ROOT/"tools"))
from mossrail_save_server import make_server
from mossrail_save_store import Store


class PersistenceCLI(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.db=self.root/"local.db"
        self.key=["--scope","local","--owner","tester","--slot","neon"]

    def run_cli(self,action,*args,wanted=0,db=None):
        proc=subprocess.run([sys.executable,CLI,"--db",db or self.db,action,*self.key,*map(str,args)],
                            cwd=ROOT,capture_output=True,timeout=30)
        self.assertEqual(wanted,proc.returncode,proc.stderr.decode())
        return proc

    def engine(self,*args):
        proc=subprocess.run([ENGINE,*map(str,args)],cwd=ROOT,capture_output=True,timeout=30)
        self.assertEqual(proc.returncode,0,proc.stderr.decode())

    def test_cli_preserves_engine_save_bytes_and_simulation(self):
        script=DEMO/"input.json"
        slot=self.root/"slot"
        native=self.root/"native"
        real=self.root/"baseline"
        self.engine("--project",DEMO,"--input",script,"--frames",100,"--headless",1,"--ecs",1,
                    "--save-root",slot,"--save-slot","neon","--autosave",25,"--out",native)
        original=slot/"neon.save.json"
        payload=original.read_bytes()
        result=json.loads(self.run_cli("capture-native","--world","ronda","--checkpoint",original,
                          "--ecs",native/"world.ecs.json","--expected",0).stdout)
        self.assertEqual((result["rev"],result["owner"]),(1,"tester"))
        restored=self.root/"restored"
        restored.mkdir(mode=0o700)
        extracted=restored/"neon.save.json"
        self.run_cli("extract-native","--world","ronda","--out",extracted)
        self.assertEqual(extracted.read_bytes(),payload)
        self.assertEqual(extracted.stat().st_mode&0o777,0o600)
        self.run_cli("extract-native","--world","ronda","--out",extracted,wanted=2)
        bad=self.root/"bad.json"
        bad.write_bytes(payload.replace(b'"next_frame":100',b'"next_frame":101'))
        self.assertIn(b'MR_SAVE_NATIVE',self.run_cli("capture-native","--world","ronda","--checkpoint",bad,
                                                     "--ecs",native/"world.ecs.json","--expected",1,wanted=2).stderr)
        source=json.loads(script.read_text())["events"]
        at100=[e for e in source if e["frame"]<=100][-1]["keys"]
        suffix={"events":[{"frame":0,"keys":at100},*[{**e,"frame":e["frame"]-100} for e in source if e["frame"]>100]]}
        tail=self.root/"suffix.json"
        tail.write_text(json.dumps(suffix))
        self.engine("--project",DEMO,"--input",script,"--frames",200,"--headless",1,"--ecs",1,"--out",real)
        follow=self.root/"follow"
        self.engine("--project",DEMO,"--input",tail,"--frames",100,"--headless",1,"--ecs",1,"--resume",1,
                    "--save-root",restored,"--save-slot","neon","--out",follow)
        def frames(p):return json.loads((p/"telemetry.json").read_bytes())["frames"]
        self.assertEqual(frames(native)+frames(follow),frames(real))
        self.assertEqual((follow/"world.ecs.json").read_bytes(),(real/"world.ecs.json").read_bytes())

    def test_async_cli_and_explicit_scope_checked_before_sync(self):
        old=self.root/"state.json"
        old.write_text(json.dumps({"version":1,"profile":{"id":"tester","options":{"volume":70}},
                                   "worlds":{"ronda":{"entities":{},"components":{}}}}))
        result=json.loads(self.run_cli("put","--expected",0,"--autosave",old).stdout)
        self.assertEqual(result["rev"],1)
        host=Store(self.root/"remote.db")
        local_token=hashlib.sha256(b"fixture-local-save-token").hexdigest()
        wrong_token=hashlib.sha256(b"fixture-server-save-token").hexdigest()
        token_path=self.root/"token"
        token_path.touch(mode=0o600)
        token_path.write_text(wrong_token)
        with make_server(host,{local_token:("local","tester"),wrong_token:("server","tester")}) as service:
            worker=threading.Thread(target=service.serve_forever,daemon=True)
            worker.start()
            try:
                args=["--port",service.server_port,"--token-file",token_path,"--expected",0]
                refused=self.run_cli("sync",*args,"--direction","push",wanted=2)
                self.assertIn(b"MR_SAVE_AUTH",refused.stderr)
                self.assertNotIn(wrong_token.encode(),refused.stderr)
                self.assertEqual([],host.history("server","tester","neon"))
                token_path.write_text(local_token)
                pushed=json.loads(self.run_cli("sync",*args,"--direction","push").stdout)
                self.assertEqual(pushed["sha256"],result["sha256"])
                replica=self.root/"replica.db"
                pulled=json.loads(self.run_cli("sync",*args,"--direction","pull",db=replica).stdout)
                self.assertEqual(pulled["sha256"],pushed["sha256"])
                copy=self.root/"export.json"
                self.run_cli("get","--out",copy,db=replica)
                self.assertEqual(json.loads(copy.read_bytes())["profile"]["preferences"],{"volume":70})
                self.assertEqual(0o600,copy.stat().st_mode&0o777)
            finally:
                service.shutdown()
                worker.join(5)


if __name__=="__main__":
    unittest.main()
