#!/usr/bin/env python3
"""Convex tiled navigation geometry, weighted portals and authored links."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from mossrail_document import Fault
from mossrail_nav_mesh import build
from mossrail_nav_tiles import TileStore


def corners(x,y=0,z=0,size=1):
    return [[x,y,z],[x+size,y,z],[x+size,y,z+size],[x,y,z+size]]


def tile(name,p,*,weight=1,modes=None):
    return {"version":1,"id":name,"regions":[
        {"id":"room","cost":weight,"polygon":p,"modes":modes or ["walk"]}]}


def link(**extra):
    return {"id":"stairs","src":"West.room","dst":"Upper.room","modes":["walk"],"cost":3700,
            "bidirectional":False,**extra}


class NavMesh(unittest.TestCase):
    def test_exact_shared_edges_across_tiles_and_weighted_centroid_cost(self):
        west=tile("West",corners(0),weight=2,modes=["walk","water"])
        east=tile("East",list(reversed(corners(1))),weight=3,modes=["vehicle","walk"])
        result=build([west,east],[])
        self.assertEqual(result,build([east,west],[]))
        self.assertEqual(list(result["nodes"]),["East.room","West.room"])
        self.assertEqual(result["nodes"]["West.room"]["center"],[.5,0,.5])
        self.assertEqual(len(result["edges"]),2)
        for portal in result["edges"]:
            self.assertEqual((portal["kind"],portal["cost"],portal["point"],portal["modes"]),
                             ("portal",2500,[1,0,.5],["walk"]))
        self.assertEqual({(e["src"],e["dst"]) for e in result["edges"]},
                         {("West.room","East.room"),("East.room","West.room")})
        offset=tile("East",corners(1,z=.2))
        self.assertEqual(build([west,offset],[])["edges"],[],"partial edges may not be guessed as portals")

    def test_floor_links_are_directional_and_never_imply_a_mode_transition(self):
        west=tile("West",corners(0),modes=["walk","air"])
        upper=tile("Upper",corners(0,y=4),modes=["air"])
        held=build([west,upper],[link(modes=["walk","air"],cost=7)])
        self.assertEqual(held["edges"],[{
            "id":"stairs","src":"West.room","dst":"Upper.room","cost":7,
            "modes":["air"],"kind":"off_mesh","point":None,
        }])
        self.assertEqual(build([west],[link()])["edges"],[])
        self.assertEqual(build([west,upper],[link()])["edges"],[])
        reverse = build([west,upper],[link(bidirectional=True,modes=["air"])])["edges"]
        self.assertEqual({(edge["id"],edge["src"],edge["dst"]) for edge in reverse},
                         {("stairs","West.room","Upper.room"),("stairs:reverse","Upper.room","West.room")})

    def test_irregular_polygon_true_area_centroid(self):
        trapezoid=[[0,0,0],[4,0,0],[2,0,2],[0,0,2]]
        result=build([tile("Wide",trapezoid)],[])["nodes"]["Wide.room"]["center"]
        self.assertAlmostEqual(result[0],14/9)
        self.assertAlmostEqual(result[2],8/9)
        self.assertEqual(result[1],0)

    def test_rejects_degenerate_nonplanar_overlapping_nonmanifold_and_bad_refs(self):
        west=tile("West",corners(0))
        east=tile("East",corners(1))
        slope=tile("Slope",[[1,0,0],[2,1,0],[2,1,1],[1,0,1]])
        for tiles,links,code in (
            ([tile("Bad",[[0,0,0],[2,0,0],[1,0,1],[2,0,2],[0,0,2]])],[],"MR_NAV_MESH_GEOMETRY"),
            ([tile("Bad",[[0,0,0],[1,0,0],[1,.5,1],[0,0,1]])],[],"MR_NAV_MESH_GEOMETRY"),
            ([tile("Bad",[[0,0,0],[1,0,0],[float("inf"),0,1],[0,0,1]])],[],"MR_NAV_MESH_GEOMETRY"),
            ([west,tile("Overlap",corners(.1,z=.1))],[],"MR_NAV_MESH_GEOMETRY"),
            ([west,east,slope],[],"MR_NAV_MESH_GEOMETRY"),
            ([west,east],[link(src="West.missing",dst="East.room")],"MR_NAV_MESH_REFERENCE"),
            ([west,east],[link(src="../West.room",dst="East.room")],"MR_NAV_MESH_REFERENCE"),
        ):
            with self.subTest(code=code),self.assertRaises(Fault) as caught:
                build(tiles,links)
            self.assertEqual(caught.exception.data["code"],code)

    def test_byte_pinned_tile_loading_preserves_inactive_links_and_rejects_unknown_prefix(self):
        with tempfile.TemporaryDirectory(prefix="mossrail-nav-mesh-") as t:
            root=Path(t)
            documents=[tile("West",corners(0)),tile("Upper",corners(0,y=4))]
            refs=[]
            for doc in documents:
                name=doc["id"]+".json"
                blob=json.dumps(doc).encode()
                (root/name).write_bytes(blob)
                refs.append({"id":doc["id"],"path":name,"sha256":hashlib.sha256(blob).hexdigest()})
            manifest=root/"manifest.json"
            manifest.write_text(json.dumps({"version":1,"tiles":refs,"links":[link()]}))
            store=TileStore(manifest)
            store.set_active(["West"])
            self.assertEqual(build(store.documents(),store.links())["edges"],[])
            store.set_active(["Upper","West"])
            self.assertEqual(build(store.documents(),store.links())["edges"][0]["id"],"stairs")
            manifest.write_text(json.dumps({"version":1,"tiles":refs,"links":[link(dst="Missing.room")]}))
            with self.assertRaises(Fault):
                TileStore(manifest)


if __name__=="__main__":
    unittest.main()
