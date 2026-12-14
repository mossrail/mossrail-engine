"""Actual scene transaction followed by a digest-only monitor observation."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
ENGINE=ROOT/"build/engine"


class MonitorScene(unittest.TestCase):
    def test_readable_snapshot_does_not_modify_committed_scene(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)
            source=path/"scene.json"
            source.write_text(json.dumps({"version":1,"nodes":[{"id":"marker","local":{"position":[0,0]}}]}))
            (path/"ops.json").write_text(json.dumps([{"op":"set_local","id":"marker","local":{"position":[4,5]}}]))
            cli=[ROOT/"mossrail","--workspace",path,"--engine",ENGINE]
            def call(*args):
                return json.loads(subprocess.check_output([*cli,*args],timeout=10))
            before=hashlib.sha256(source.read_bytes()).hexdigest()
            edited=call("scene","apply","scene.json","--expected-revision",before,"--ops","ops.json")
            self.assertEqual(edited["before"],before)
            self.assertNotEqual(edited["after"],before)
            raw=source.read_bytes()
            snapshot={p.relative_to(path).as_posix():p.read_bytes() for p in path.rglob("*") if p.is_file()}
            call("monitor","create","--journal","monitor-records","--session","test","--agent","worker")
            result=call("monitor","scene","--journal","monitor-records","--session","test","--scene","scene.json")
            history=result["sessions"][0]["events"]
            self.assertEqual(history[-1],{"kind":"snapshots","operation":"scene-audit",
                "subject":"scene-sha256:"+hashlib.sha256(raw).hexdigest(),"status":"observed",
                "detail":"verified=1; gaps=0; current_tip_match=True"})
            for name,content in snapshot.items():
                self.assertEqual((path/name).read_bytes(),content)
            self.assertEqual(call("monitor","status","--journal","monitor-records","--session","test"),result)


if __name__=="__main__":
    if len(sys.argv)==2 and not sys.argv[1].startswith("-"):
        ENGINE=Path(sys.argv.pop()).resolve()
    unittest.main()
