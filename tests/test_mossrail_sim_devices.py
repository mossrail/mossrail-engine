from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from mossrail_sim_devices import normalize
from mossrail_document import Fault

def event(frame,device,state):
    return dict(frame=frame,device=device,state=state)

class Devices(unittest.TestCase):
    def test_union_threshold_heartbeat_and_release(self):
        g=dict(x=500,y=-499,a=True,b=False)
        mouse=dict(dx=0,dy=1,primary=True,secondary=False)
        events=[event(0,'keyboard',['left','up']),event(0,'gamepad',g),
                event(1,'mouse',mouse),event(2,'keyboard',[]),event(2,'gamepad',g),
                event(3,'touch',['right']),event(4,'virtual',['left']),
                event(5,'virtual',[]),event(6,'gamepad',dict(x=-500,y=-500,a=False,b=False))]
        keys=[row['keys'] for row in normalize(events,8)]
        self.assertEqual(keys,[['up','jump'],['jump','interact'],['right','down','jump','interact'],
                               ['right','down','jump','interact'],['down','jump','interact'],
                               ['right','down','jump','interact'],['interact']])
        self.assertEqual(normalize([],1),[])
        self.assertEqual(normalize([event(0,'virtual',[]),event(1,'virtual',[])],2),
                         [{'frame':0,'keys':[]},{'frame':1,'keys':[]}])
    def test_order_duplicate_device_and_type(self):
        e=event(1,'keyboard',[])
        for bad in ([e,e],[e,event(0,'touch',[])],[event(True,'touch',[])],
                    [event(3,'virtual',[])],[event(0,'touch',['jump','jump'])],
                    [event(0,'gamepad',dict(x=True,y=0,a=False,b=False))],
                    [event(0,'mouse',dict(dx=4097,dy=0,primary=False,secondary=False))]):
            with self.assertRaises(Fault) as obj:
                normalize(bad,3)
            self.assertEqual(obj.exception.data['code'],'MR_SIM_DEVICES')
if __name__=='__main__':
    unittest.main()
