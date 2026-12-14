#!/usr/bin/env python3
"""Check deterministic tracking, framing, path switches and obstruction."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from mossrail_camera_director import Director
from mossrail_document import Fault


def camera(name="follow", channel="main", mode="third-person", projection="perspective", **kw):
    return {"id":name,"channel":channel,"mode":mode,"projection":projection,**kw}


def director(*rows):
    return Director({"version":1,"cameras":list(rows)})


class Motion(unittest.TestCase):
    def test_follow_dead_zone_damping_bounds_and_anchors(self):
        cam=director(camera(dead_zone=1,damping=.5,bounds={"min":[0,-10,-10],"max":[4,10,10]}))
        self.assertEqual(cam.step(0,[0,0,0],0,[])["main"]["target"][0],0)
        self.assertEqual(cam.step(1,[.3,0,0],0,[])["main"]["target"][0],0)
        self.assertEqual(cam.step(2,[8,0,0],0,[])["main"]["target"][0],1.5)
        self.assertEqual(cam.step(3,[8,0,0],0,[])["main"]["target"][0],2.25)
        multi=director(camera(mode="topdown",projection="orthographic",anchors=[[12,0,0]],span=3))
        view=multi.step(0,[0,0,0],0,[])["main"]
        self.assertEqual(view["target"],[6,0,0])
        self.assertAlmostEqual(view["span"],13.2)

    def test_named_priorities_path_blend_zoom_and_detachment(self):
        follow=camera(zoom=[{"frame":0,"value":1},{"frame":4,"value":2}])
        cut=camera("cut",mode="cinematic",priority=5,**{"from":2,"until":5,"blend_ticks":2,"path":[
            {"frame":0,"eye":[2,4,0],"target":[0,1,0]},
            {"frame":2,"eye":[4,6,0],"target":[0,1,2]}]})
        mini=camera("mini-map","mini",mode="topdown",projection="orthographic",
                    shake={"amplitude":.08,"period":6,"seed":33})
        a,b=director(follow,cut,mini),director(follow,cut,mini)
        views=[]
        for frame in range(5):
            view=a.step(frame,[0,0,0],0,[])
            self.assertEqual(view,b.step(frame,[0,0,0],0,[]))
            views.append(view)
        self.assertLess(views[1]["main"]["fov"],views[0]["main"]["fov"])
        self.assertEqual(views[2]["main"]["eye"],[1,3.4,-3])
        self.assertEqual(views[3]["main"]["eye"],[3,5,0])
        self.assertEqual(views[4]["main"]["target"],[0,1,2])
        self.assertEqual(a.inspect()["main"],{"camera":"cut","blend":None,"obstruction":None})
        self.assertEqual(views[4]["mini"]["projection"],"orthographic")
        views[4]["main"]["eye"][0]=-999
        self.assertEqual(a.inspect()["main"],b.inspect()["main"])

    def test_first_person_yaw_and_obstruction_fail_closed(self):
        fp=director(camera(mode="first-person"))
        view=fp.step(0,[0,0,0],90,[])["main"]
        self.assertTrue(view["hide_player"])
        self.assertAlmostEqual(view["target"][0],1)
        self.assertAlmostEqual(view["target"][2],0)
        wall={"id":"near-wall","min":[-1,0,-4],"max":[1,5,-3]}
        buried={"id":"buried","min":[-1,0,-1],"max":[1,2,1]}
        follow=director(camera(radius=.25))
        with self.assertRaises(Fault) as result:
            follow.step(0,[0,0,0],0,[buried])
        self.assertEqual(result.exception.data["code"],"MR_CAMERA_OBSTRUCTION")
        safe=follow.step(0,[0,0,0],0,[wall])["main"]
        self.assertGreater(safe["eye"][2],-2.75)
        self.assertEqual(follow.inspect()["main"]["obstruction"],"near-wall")
        optout=director(camera(radius=0))
        self.assertEqual(optout.step(0,[0,0,0],0,[wall])["main"]["eye"][2],-6)

    def test_reject_unknown_bounds_and_nonfinite_parameters(self):
        for row in (camera(unknown=True),camera(damping=True),camera(span=float("nan")),
                    camera(bounds={"min":[3,0,0],"max":[2,0,0]})):
            with self.assertRaises(Fault):
                director(row)
        with self.assertRaises(Fault):
            director(camera()).step(0,[0,0,0],float("inf"),[])


if __name__=="__main__":
    unittest.main()
