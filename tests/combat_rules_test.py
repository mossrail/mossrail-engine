"""Deterministic reducer, turn-state invariants and command-line transport."""
from copy import deepcopy
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from combat_rules import CombatError, bootstrap, compile_encounter, execute, reduce


def ability(aid, power, cooldown=0, effects=(), heal=False, target=None):
    return dict(id=aid,kind="heal" if heal else "damage",power=power,
        target=target or ("ally" if heal else "enemy"),cooldown=cooldown,effects=list(effects))


def fighter(fid,team,hp=20,armor=0,abilities=("tap","venom","heal","strike")):
    return dict(id=fid,team=team,max_hp=hp,armor=armor,abilities=list(abilities))


STANDARD={"version":1,"fighters":[fighter("reed","blue",armor=1),
    fighter("fern","orange",armor=2),fighter("moss","blue")],
    "abilities":[ability("tap",4),ability("heal",6,heal=True),
        ability("strike",99),ability("venom",5,2,[{"name":"poison","duration":2,"strength":3},
                                                {"name":"stun","duration":1}])]}


def use(state, aid, target):
    return dict(op="use",expected_turn=state["turn"],ability=aid,target=target)


def pass_turn(state):
    return dict(op="pass",expected_turn=state["turn"])


class CombatTest(unittest.TestCase):
    def setUp(self):
        self.enc=compile_encounter(STANDARD)
        self.init=bootstrap(self.enc)

    def step(self,state,*args):
        c=use(state,*args) if args else pass_turn(state)
        return reduce(self.enc,state,c)["state"]

    def raises(self, code, fn, *args):
        with self.assertRaises(CombatError) as raised:
            fn(*args)
        self.assertEqual(raised.exception.data["code"],code)

    def test_poison_stun_cooldown_and_healing(self):
        before=deepcopy(self.init)
        out=reduce(self.enc,self.init,use(self.init,"venom","fern"))
        self.assertEqual(self.init,before)
        s=out["state"]
        self.assertEqual(s["fighters"]["fern"]["hp"],14) # (power - armor) and initial tick
        self.assertTrue(s["stunned"])
        self.assertEqual([x["type"] for x in out["events"]],["ability","damage","effect","effect","damage"])
        self.raises("CR_STUNNED",reduce,self.enc,s,use(s,"tap","reed"))
        s=self.step(s) # moss
        s=self.step(s) # reed
        self.assertEqual(s["fighters"]["reed"]["cooldowns"],{"venom":2})
        self.raises("CR_COOLDOWN",reduce,self.enc,s,use(s,"venom","fern"))
        s=self.step(s) # fern, second and final status tick
        self.assertEqual(s["fighters"]["fern"]["hp"],11)
        self.assertFalse(s["stunned"])
        self.assertFalse(s["fighters"]["fern"]["effects"])
        s=self.step(s,"tap","reed")
        self.assertEqual(s["fighters"]["reed"]["hp"],17)
        s=self.step(s,"heal","reed")
        self.assertEqual(s["fighters"]["reed"]["hp"],20)
        self.assertEqual(s["fighters"]["reed"]["cooldowns"],{"venom":1})
        s=self.step(self.step(self.step(s)))
        self.assertFalse(s["fighters"]["reed"]["cooldowns"])
        self.assertEqual(self.step(s,"venom","fern")["fighters"]["fern"]["hp"],5)

    def test_dead_skip_victory_via_poison(self):
        data=deepcopy(STANDARD)
        data["fighters"][1]["max_hp"]=5
        enc=compile_encounter(data);s=bootstrap(enc)
        out=reduce(enc,s,use(s,"venom","fern"))
        self.assertEqual(out["winner"],"blue")
        self.assertIsNone(out["state"]["active"])
        self.assertEqual(out["state"]["fighters"]["fern"],{"hp":0,"cooldowns":{},"effects":{}})
        self.assertEqual(out["events"][-1],{"type":"finished","winner":"blue"})
        self.raises("CR_FINISHED",reduce,enc,out["state"],pass_turn(out["state"]))
        # Additional enemy survives; a poison defeat must skip the candidate.
        data["fighters"].append(fighter("dune","orange"))
        enc=compile_encounter(data);s=bootstrap(enc)
        out=reduce(enc,s,use(s,"venom","fern"))
        self.assertIsNone(out["winner"])
        self.assertEqual(out["state"]["active"],"moss")

    def test_target_and_revision_rejections(self):
        self.raises("CR_TARGET",reduce,self.enc,self.init,use(self.init,"tap","moss"))
        self.raises("CR_TARGET",reduce,self.enc,self.init,use(self.init,"heal","fern"))
        self.raises("CR_STALE_TURN",reduce,self.enc,self.init,{"op":"pass","expected_turn":1})
        bad=deepcopy(self.init);bad["fighters"]["fern"]["hp"]=1000
        self.raises("CR_SCHEMA",reduce,self.enc,bad,pass_turn(bad))
        bad=deepcopy(self.init);bad["fighters"]["reed"]["effects"]={"poison":{"duration":21,"strength":2}}
        self.raises("CR_SCHEMA",reduce,self.enc,bad,pass_turn(bad))
        bad=deepcopy(STANDARD);bad["abilities"].append(bad["abilities"][0])
        self.raises("CR_DUPLICATE_ID",compile_encounter,bad)
        bad=deepcopy(STANDARD);bad["fighters"][0]["abilities"]=["missing"]
        self.raises("CR_SCHEMA",compile_encounter,bad)
        self.raises("CR_ABILITY",reduce,self.enc,self.init,use(self.init,"missing","fern"))

    def test_replays(self):
        rng=random.Random(187643)
        for _ in range(100):
            s=bootstrap(self.enc)
            for _ in range(40):
                if s["active"] is None: break
                turn=s["turn"]
                aid=rng.choice(["tap","tap","venom","heal","strike"])
                target=rng.choice(["reed","fern","moss"])
                c=use(s,aid,target)
                try:
                    out=reduce(self.enc,s,c)
                except CombatError:
                    c=pass_turn(s)
                    out=reduce(self.enc,s,c)
                same_wire=json.loads(json.dumps(s,sort_keys=True))
                self.assertEqual(out,reduce(self.enc,same_wire,c))
                self.assertEqual(out["state"]["turn"],turn+1)
                self.assertEqual(s["turn"],turn)
                for f in self.enc.fighters:
                    v=out["state"]["fighters"][f.id]
                    self.assertLessEqual(v["hp"],f.hp)
                    self.assertGreaterEqual(v["hp"],0)
                    if v["hp"]==0:
                        self.assertFalse(v["effects"] or v["cooldowns"])
                s=out["state"]

    def test_programmatic_entry(self):
        start=execute("start",{"encounter":STANDARD})
        self.assertEqual(start["state"],self.init)
        req={"encounter":STANDARD,"state":start["state"],"command":use(start["state"],"venom","fern")}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"request.json"
            path.write_text(json.dumps(req),encoding="utf-8")
            run=lambda:subprocess.run([sys.executable,ROOT/"tools/combat_rules.py","step",path],
                                     capture_output=True,timeout=5)
            p=run()
            self.assertEqual(p.returncode,0,p.stderr)
            self.assertEqual(json.loads(p.stdout),execute("step",req))
            path.write_text('{"encounter":{},"encounter":{}}')
            p=run();self.assertEqual(p.returncode,2)
            self.assertEqual(json.loads(p.stderr)["diagnostics"][0]["code"],"CR_JSON")


if __name__=="__main__":
    unittest.main(verbosity=2)
