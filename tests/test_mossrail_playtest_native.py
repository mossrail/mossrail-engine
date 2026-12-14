"""No synthetic playtest claims: derive counts from a real native playthrough."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path(sys.argv.pop(1)).resolve() if len(sys.argv)>1 else ROOT/"build/engine"
BASE=ROOT/"demos/portable/ronda-neon"
ADAPTER=ROOT/"tools/mossrail_playtest_native.py"
PROFILE=ROOT/"fixtures/gameplay-framework/ronda-neon.json"


class NativePlaytest(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.raw=self.root/"private-name-should-not-appear.json"
        self.out=self.root/"session.json"

    @staticmethod
    def run_cmd(*args):
        return subprocess.run([str(arg) for arg in args],cwd=ROOT,capture_output=True,timeout=20)

    def test_consent_and_native_defeat_ability_respawn(self):
        profile=json.loads(PROFILE.read_bytes())
        profile["commands"].append({"frame":110,"action":{"type":"damage","amount":100}})
        modified=self.root/"match.json"
        modified.write_text(json.dumps(profile))
        run=self.run_cmd(ENGINE,"gameplay-framework","run",modified,"--project",BASE,"--input",
                         BASE/"input.json","--frames","117")
        self.assertEqual(run.returncode,0,run.stderr.decode())
        self.raw.write_bytes(run.stdout)
        command=[sys.executable,ADAPTER,self.raw,"--arm","A","--out",self.out]
        no=self.run_cmd(*command)
        self.assertEqual((no.returncode,no.stderr,no.stdout),(2,b"MR_PLAYTEST_CONSENT\n",b""))
        self.assertFalse(self.out.exists())
        ok=self.run_cmd(*command,"--ack-consent")
        self.assertEqual(ok.returncode,0,ok.stderr.decode())
        native=json.loads(run.stdout)
        self.assertEqual(sorted(row["frame"] for row in native["events"] if row["rules"]["respawn"]),[112])
        result=json.loads(self.out.read_bytes())
        self.assertEqual((result["schema"],result["ticks"],result["level_ticks"],result["outcome"]),
                         ("mossrail.playtest-session/v1",117,117,"stopped"))
        self.assertEqual(result["events"]["defeated"],1)
        self.assertEqual(result["events"]["respawn"],1)
        self.assertEqual(result["events"]["ability_used"],1)
        self.assertEqual(result["events"]["ability_denied"],1)
        self.assertEqual((result["cells"],result["routes"],result["performance"]["samples"]),([],[],0))
        original=self.out.read_bytes()
        for exact in (b"private-name",b"keeper",b'"pivot"',b'"controller"',b'"pawn"'):
            self.assertNotIn(exact,original)
        self.assertEqual((self.out.stat().st_mode&0o777),0o600)
        self.assertEqual(2,self.run_cmd(*command,"--ack-consent").returncode)
        self.assertEqual(self.out.read_bytes(),original)

    def test_native_loot_is_counted_without_identity(self):
        world=self.root/"rogue"
        made=self.run_cmd(ENGINE,"--new",world,"--template","roguelike")
        self.assertEqual(made.returncode,0,made.stderr.decode())
        run=self.run_cmd(ENGINE,"gameplay-framework","run",PROFILE,"--project",world,"--input",
                         ROOT/"tests/fixtures/roguelike-input.json","--frames","120")
        self.assertEqual(run.returncode,0,run.stderr.decode())
        events=[event for row in json.loads(run.stdout)["events"] for event in row["engine"]
                if event["type"]=="coin"]
        self.assertGreaterEqual(len(events),2)
        self.raw.write_bytes(run.stdout)
        proc=self.run_cmd(sys.executable,ADAPTER,self.raw,"--ack-consent","--arm","B","--out",self.out)
        self.assertEqual(proc.returncode,0,proc.stderr.decode())
        exported=self.out.read_bytes()
        self.assertEqual(json.loads(exported)["events"]["coin"],len(events))
        self.assertNotIn(b'"instance"',exported)
        self.assertNotIn(b'"item"',exported)

    def test_bad_and_symlink_input_do_not_leak_paths(self):
        self.raw.write_text('{"schema":"oops","path":"sensitive input"}')
        target=self.root/"link.json"
        target.symlink_to(self.raw.name)
        for candidate in (self.raw,target):
            run=self.run_cmd(sys.executable,ADAPTER,candidate,"--ack-consent","--arm","B","--out",self.out)
            self.assertEqual(run.returncode,2)
            self.assertNotIn(b"sensitive",run.stderr)
            self.assertNotIn(str(self.root).encode(),run.stderr)
            self.assertFalse(self.out.exists())


if __name__=="__main__":
    unittest.main()
