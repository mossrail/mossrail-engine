from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from mossrail_document import Fault
from mossrail_optimize_schedule import run


def example():
    return {'ticks':12,'near_radius':6,'far_period':3,'camera':[[0,0]],'bodies':[
        {'id':k,'position':[x,0],'velocity':[0,0],'grounded':True}
        for k,x in [('near-a',0),('near-b',0),('far',100)]],
        'impulses':[{'tick':3,'id':'far','delta':[0,4]}]}


class Schedule(unittest.TestCase):
    def test_reduces_real_operations_and_preserves_outputs(self):
        d=run(None,example())
        self.assertTrue(all(d['invariants'].values()))
        self.assertTrue(all(n>0 for n in d['operation_savings'].values()))
        self.assertEqual(d['optimized']['operations']['wakeups'],1)
        self.assertEqual(d['operation_savings']['network_batches'],12)
        self.assertFalse(d['external_network_used'])

    def test_moving_camera_prioritizes_new_near_body_and_wake_keeps_trajectory(self):
        src=example()
        src['camera']=[[0,0]]*4+[[105,0]]*8
        src['near_radius']=10
        src['impulses']=[{'tick':3,'id':'far','delta':[1,4]}]
        d=run(None,src)
        self.assertTrue(all(d['invariants'].values()))
        self.assertEqual(d['optimized']['operations']['critical_updates'],16)
        self.assertEqual(d['optimized']['bodies']['far']['position'],[109,0])

    def test_invalid_fake_ground_and_duplicate_impulses_rejected(self):
        src=example()
        src['bodies'][0]['position'][1]=1
        with self.assertRaises(Fault):
            run(None,src)
        src=example()
        src['impulses']*=2
        with self.assertRaises(Fault):
            run(None,src)


if __name__=='__main__':
    unittest.main()
