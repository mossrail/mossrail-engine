"""Strict opt-in framework contract, tested against the real engine CLI."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path(sys.argv.pop(1)).resolve() if len(sys.argv)>1 else ROOT/"build/engine"
BASE=ROOT/"demos/portable/ronda-neon"
PRESET=json.loads((ROOT/"fixtures/gameplay-framework/ronda-neon.json").read_bytes())


class Profile(unittest.TestCase):
    def setUp(self):
        context=tempfile.TemporaryDirectory()
        self.addCleanup(context.cleanup)
        self.path=Path(context.name)/"profile.json"

    def run_engine(self):
        return subprocess.run([ENGINE,"gameplay-framework","run",self.path,"--project",BASE,"--frames","200"],
                              capture_output=True, timeout=20)

    def rejects(self,data,error):
        self.path.write_text(data if isinstance(data,str) else json.dumps(data))
        before=self.path.read_bytes()
        run=self.run_engine()
        self.assertEqual(1,run.returncode)
        self.assertEqual(b"",run.stdout)
        self.assertIn(error,run.stderr.decode())
        self.assertEqual(before,self.path.read_bytes())

    def test_duplicate_and_nesting(self):
        serial=json.dumps(PRESET)
        self.rejects(serial.replace('"version": 1','"version": 1, "version": 1',1),"duplicate JSON field")
        self.rejects('{"too_deep":'+('['*34)+'0'+(']'*34)+'}',"excessive nesting")
        self.rejects(" "*270000,"invalid profile read or size")

    def test_invalid_frames_skill_ability(self):
        for frame, action, expected in [
            (200,{"type":"heal","amount":1},"expected bounded integer"),
            (190,{"type":"unlock_skill","skill":"fake-id"},"unknown skill"),
            (190,{"type":"ability","id":"fake-id"},"unknown ability"),
            (190,{"type":"damage","amount":True},"expected bounded integer"),
        ]:
            with self.subTest(expected=expected):
                profile=copy.deepcopy(PRESET)
                profile["commands"].append({"frame":frame,"action":action})
                self.rejects(profile,expected)

    def test_no_input_survival(self):
        profile=copy.deepcopy(PRESET)
        profile["commands"]=[]
        profile["rules"].update(mode="survival",timer_ticks=3,objectives=[])
        self.path.write_text(json.dumps(profile))
        run=self.run_engine()
        self.assertEqual(0,run.returncode,run.stderr.decode())
        report=json.loads(run.stdout)
        self.assertEqual("won",report["rules"]["phase"])
        self.assertEqual(3,report["processed_frames"])
        self.assertEqual(report["initial_pivot"],report["final_pivot"])
        self.assertEqual(run.stdout,self.run_engine().stdout)


if __name__=="__main__":
    unittest.main()
