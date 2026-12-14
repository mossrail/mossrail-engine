"""A GOAP plan consumes an observed in-game supply only after real arrival."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]


class SupplyCLI(unittest.TestCase):
    def test_actual_plan_motion_and_one_use_receipt(self):
        source=json.loads((ROOT/"fixtures/npc-simulation/watchpost.json").read_text())
        actor=next(a for a in source["actors"] if a["id"]=="sentry")
        source.update(actors=[{**actor,"hunger":90,"schedule":[]}],ticks=4,goal={"agent":"sentry","at":[9,5]},
                      stimuli=[{"tick":0,"id":"supply","at":[9,5],"noise":0,"kind":"supply","active":True}])
        with tempfile.TemporaryDirectory() as lab:
            path=Path(lab)/"case.json"
            path.write_text(json.dumps(source))
            result=json.loads(subprocess.check_output([ROOT/"mossrail","--workspace",lab,"npc","simulate",
                                                       "--scenario","case.json","--require-goal"],timeout=10))
        first=result["frames"][0]
        seen=first["actors"][0]
        self.assertEqual(seen["goap"]["actions"],["reach_supply","consume_supply"])
        self.assertEqual((seen["before"],seen["after"]),([10,5],[9,5]))
        self.assertEqual(seen["needs"]["performed"],"consume_supply")
        self.assertEqual(seen["needs"]["hunger"],45)
        self.assertEqual(first["consumed_supplies"],["supply"])
        self.assertTrue(all(not row["consumed_supplies"] for row in result["frames"][1:]))


if __name__=="__main__":
    unittest.main()
