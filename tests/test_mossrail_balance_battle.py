"""Verify rank and probability boundaries independently of the A/B runner."""
import copy
import json
from pathlib import Path
from random import Random
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_balance_battle import curve_ppm, sample, validate
from mossrail_document import Fault

class Battle(unittest.TestCase):
    def setUp(self):
        self.raw=json.loads((ROOT/'fixtures/balance-lab/baseline.json').read_bytes())['combat']

    def test_probability_boundary_and_monte_carlo(self):
        self.raw['base'].update(enemy_hp=1,turn_limit=1)
        self.raw['powers'][0]['hit_curve']=[[1,500000]]
        model=validate(self.raw)
        class Rng:
            def __init__(self,n):
                self.calls=0
                self.n=n
            def randrange(self,limit):
                assert limit==1_000_000
                self.calls+=1
                return self.n
        for n,won in [(499999,True),(500000,False)]:
            rng=Rng(n)
            self.assertEqual(sample(model,'lanca',1,rng),{'won':won,'turns':1,'ticks':9})
            self.assertEqual(rng.calls,2)
        wins=sum(sample(model,'lanca',1,Random(seed))['won'] for seed in range(4096))
        self.assertEqual(wins,2046)

    def test_curve_and_guards(self):
        self.assertEqual(curve_ppm([[2,1000],[4,0]],1),1000)
        self.assertEqual(curve_ppm([[2,1000],[4,0]],3),500)
        self.assertEqual(curve_ppm([[2,1000],[4,0]],5),0)
        self.raw['base'].update(player_hp=1,enemy_hit_ppm=1_000_000)
        self.raw['powers'][0].update(hit_curve=[[1,0]],guard_formula=[0,100_000])
        model=validate(self.raw)
        self.assertEqual(sample(model,'lanca',1,Random(2))['turns'],1)
        self.assertEqual(sample(model,'lanca',2,Random(2))['turns'],12)
        for wrong in ([[0,0]],[[1,1],[1,2]],[[1,1_000_001]],[[True,1]]):
            bad=copy.deepcopy(self.raw)
            bad['powers'][0]['hit_curve']=wrong
            with self.assertRaises(Fault):
                validate(bad)

if __name__=='__main__':
    unittest.main()
