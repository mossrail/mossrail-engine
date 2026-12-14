"""Follow the other authored quest branch after an actual native goal."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path(sys.argv.pop(1)).resolve() if len(sys.argv)>1 else ROOT/"build/engine"
DEMO=ROOT/"demos/portable/ronda-neon"
PROFILE=ROOT/"fixtures/narrative-portable/ronda.json"
RUNNER=ROOT/"tools/mossrail_narrative_native.cjs"


class Detour(unittest.TestCase):
    def test_decline_then_return_through_actual_native_interaction(self):
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp)
            script=json.loads((DEMO/"input.json").read_bytes())
            script["events"] += [
                {"frame":200,"keys":["down"]},{"frame":221,"keys":["left"]},
                {"frame":280,"keys":["interact"]},{"frame":281,"keys":[]} ]
            (d/"input.json").write_text(json.dumps(script))
            (d/"actions.json").write_text(json.dumps([
                {"frame":19,"action":{"type":"choose","choice":"decline"}},
                {"frame":20,"action":{"type":"close_dialogue"}} ]))
            def native(n, name):
                subprocess.run([ENGINE,"--project",DEMO,"--input",d/"input.json","--frames",str(n),
                                "--headless","1","--out",d/name],cwd=ROOT,check=True,
                               capture_output=True,timeout=15)
                run=subprocess.run(["node",RUNNER,"replay",PROFILE,d/name/"telemetry.json",d/"actions.json"],
                                   cwd=ROOT,capture_output=True,timeout=15)
                self.assertEqual(run.returncode,0,run.stderr.decode())
                return json.loads(run.stdout)["inspection"]
            part=native(200,"goal")
            patrol=next(row for row in part["view"]["journal"] if row["id"]=="patrol")
            self.assertEqual((patrol["status"],patrol["stage"]),("active","return"))
            self.assertNotIn("codex.exit",part["view"]["codex"])
            end=native(300,"complete")
            patrol=next(row for row in end["view"]["journal"] if row["id"]=="patrol")
            self.assertEqual("complete",patrol["status"])
            self.assertFalse(end["state"]["variables"]["follow"])
            self.assertIn("codex.exit",end["view"]["codex"])
            frames=json.loads((d/"complete"/"telemetry.json").read_bytes())["frames"]
            self.assertIn({"type":"interact","actor":"keeper"},frames[280]["events"])


if __name__=="__main__":
    unittest.main()
