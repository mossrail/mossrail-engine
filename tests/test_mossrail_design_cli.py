#!/usr/bin/env python3
"""Integrated design plan, simulation, trace, and checked exit status using the actual CLI."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / "mossrail"


class DesignCLI(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.root / "game.txt").write_text("implementation witness (read only)")
        (self.root / "test.txt").write_text("test witness (read only)")
        self.plan = dict(schema="mossrail.game-design/v1",title="Neon Circuit",
          mechanics=[dict(id="delivery",summary="Carry the parcel.")],
          rules=[dict(id="route",mechanic="delivery",summary="Reach the end of the route.")],
          objectives=[dict(id="arrival",rule="route",summary="Reach the finish.")],
          progression=[dict(objective="arrival",rank=1,unlock_xp=0)],
          difficulty=[dict(id="easy",combat_pct=100,reward_pct=100),dict(id="hard",combat_pct=200,reward_pct=100)],
          restrictions=[dict(id="duration",metric="turns_p95",min=1,max=1)],
          economy=dict(starting_money=3,purchases=[dict(id="upgrade",price=5,probability_ppm=1_000_000)],
                       rewards=[dict(id="bonus",amount=4,weight=1)]),
          combat=dict(player_hp=1,enemy_hp=2,player_damage=2,enemy_damage=1,
                      player_hit_ppm=1_000_000,enemy_hit_ppm=1_000_000,turn_limit=10,seconds_per_turn=2),
          trace=[dict(id="trace",objective="arrival",implementation="game.txt",test="test.txt")])

    def call(self, data=None, *, seed=17, trials=100, gate=False):
        raw = json.dumps(self.plan if data is None else data).encode()
        (self.root / "design.json").write_bytes(raw)
        snap = {p.name:p.read_bytes() for p in self.root.iterdir()}
        out = subprocess.run([CLI,"--workspace",self.root,"design","analyze","--spec","design.json",
                             "--seed",str(seed),"--trials",str(trials),*(["--require-pass"] if gate else [])],
                             capture_output=True,timeout=10)
        self.assertEqual(snap,{p.name:p.read_bytes() for p in self.root.iterdir()})
        result = json.loads(out.stdout or out.stderr)
        if out.returncode in (0,3):
            self.assertEqual(hashlib.sha256(raw).hexdigest(),result["source_sha256"])
        return out.returncode,result

    def test_exact_model_distributions_trace_and_determinism(self):
        rc,result = self.call(gate=True)
        self.assertEqual(rc,0)
        self.assertEqual(result["schema"],"mossrail.game-design-report/v1")
        self.assertEqual((result["seed"],result["trials"]),(17,100))
        self.assertTrue(result["passed"])
        easy,hard = result["difficulty"]
        self.assertEqual((easy["wins"],hard["wins"]),(100,0))
        self.assertEqual(easy["metrics"],dict(money_median=2,reward_p95=4,turns_p95=1,seconds_p95=2,win_ppm=1_000_000))
        self.assertEqual(hard["metrics"],dict(money_median=3,reward_p95=0,turns_p95=1,seconds_p95=2,win_ppm=0))
        self.assertEqual(easy["tables"]["reward"]["distribution"],[[4,100]])
        self.assertEqual(hard["tables"]["reward"]["distribution"],[[0,100]])
        self.assertEqual(result["trace"][0]["implementation"]["sha256"],
                         hashlib.sha256((self.root/"game.txt").read_bytes()).hexdigest())
        self.assertEqual(result["design"]["progression"],self.plan["progression"])
        self.assertEqual(result["model"]["combat"],self.plan["combat"])
        self.assertEqual(result["curves"]["progression"],[[1,0]])
        self.assertEqual(result["curves"]["difficulty"],[{"id":"easy",**easy["metrics"]},
                                                        {"id":"hard",**hard["metrics"]}])
        self.assertEqual(self.call(gate=True),(rc,result))
        (self.root/"test.txt").write_text("a newer editable witness")
        self.assertNotEqual(self.call()[1]["trace"],result["trace"])

    def test_statistics_do_not_hide_failed_constraint(self):
        self.plan["restrictions"].append(dict(id="minimum-wins",metric="win_ppm",min=1,max=1_000_000))
        rc,normal = self.call()
        self.assertEqual(rc,0)
        self.assertFalse(normal["passed"])
        self.assertTrue(normal["difficulty"][0]["passed"])
        self.assertFalse(normal["difficulty"][1]["restrictions"][1]["passed"])
        self.assertEqual(self.call(gate=True),(3,normal))

    def test_schema_reference_and_work_budgets(self):
        for changes,code in [
            ({"schema":"unknown"},"MR_DESIGN_SCHEMA"),
            ({"trace":[]},"MR_DESIGN_SCHEMA"),
            ({"trace":[{**self.plan["trace"][0],"test":"unset.json"}]},"MR_DESIGN_REFERENCE"),
            ({"combat":{**self.plan["combat"],"player_hit_ppm":True}},"MR_DESIGN_SCHEMA"),
        ]:
            with self.subTest(change=changes):
                rc,data = self.call({**self.plan,**changes})
                self.assertEqual((rc,data["diagnostics"][0]["code"]),(2,code))
        big=copy.deepcopy(self.plan)
        big["difficulty"]=[dict(id=f"preset{i}",combat_pct=100,reward_pct=100) for i in range(5)]
        rc,data=self.call(big,trials=4096)
        self.assertEqual((rc,data["diagnostics"][0]["code"]),(2,"MR_DESIGN_BUDGET"))


if __name__=="__main__":
    unittest.main()
