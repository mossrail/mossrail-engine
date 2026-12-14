"""Select the nearest authorized surface in actual authored 3D geometry."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from mossrail_navigation_world import locate,mask_obstacles,simplify
from mossrail_nav_mesh import build


def floor(name,height,access):
    return {"id":name,"polygon":[[0,height,0],[4,height,0],[4,height,4],[0,height,4]],
            "cost":1,"modes":[access]}


class Locate(unittest.TestCase):
    def test_nearest_mode_and_dynamic_mask_in_a_layered_sector(self):
        graph=build([{"version":1,"id":"1Sector","regions":[floor("lower",0,"walk"),
                       floor("upper",3,"walk"),floor("air",8,"air")]}],[])
        self.assertEqual("1Sector.upper",locate(graph,[2,3.2,2],"walk",2,[])["hit"]["node"])
        self.assertEqual("1Sector.lower",locate(graph,[2,.1,2],"walk",2,[])["hit"]["node"])
        self.assertEqual("1Sector.air",locate(graph,[2,7.9,2],"air",1,[])["hit"]["node"])
        self.assertIsNone(locate(graph,[2,3.2,2],"walk",2,["1Sector.upper"])["hit"])
        self.assertIsNone(locate(graph,[5,3,2],"walk",2,[])["hit"])
        self.assertEqual([2.0,3.0,2.0],locate(graph,[2,4,2],"walk",2,[])["hit"]["point"])


    def test_boxes_block_only_their_layer_and_smoothing_preserves_jump(self):
        graph=build([{"version":1,"id":"yard","regions":[floor("low",0,"walk"),
                     floor("up",3,"walk")]}],[])
        self.assertEqual(["yard.low"],mask_obstacles(graph,[{"min":[1,-.1,1],"max":[2,1,2]}]))
        route=[{"kind":kind,"point":[x,0,0]} for kind,x in [
            ("start",0),("portal",1),("portal",2),("off_mesh_start",3),
            ("off_mesh_end",5),("portal",8),("goal",9)]]
        self.assertEqual([0,3,5,9],[item["point"][0] for item in simplify(route)])


if __name__=="__main__":
    unittest.main()
