import copy
from hashlib import sha256
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_document import Fault
from mossrail_render3d_virtual_geometry import select


def page(path, size=None):
    raw = path.encode() if size is not None else (ROOT / path).read_bytes()
    return {"path":path,"sha256":sha256(raw).hexdigest(),"bytes":len(raw) if size is None else size}


def node(id_, page_, *, x=0, radius=3, error=1, children=()):
    return {"id":id_,"center":[x,0,-20],"radius":radius,"error":error,
            "children":list(children),"page":page_}


VIEW = {"eye":[0,0,0],"forward":[0,0,-1],"near":.1,"fov_y":60,
        "viewport_height":600,"max_error_px":2}


def names(report):
    return [x["id"] for x in report["cut"]]


class VirtualGeometry(unittest.TestCase):
    def test_pinned_existing_pages_and_atomic_cut(self):
        paths = ("fixtures/workshop/scene-space-maquette.json", "fixtures/workshop/scene-space-terrace.json")
        a,b = map(page,paths)
        h = {"roots":["base"],"nodes":[node("base",a,error=4,children=("right","left")),
                                       node("left",a,x=-1,radius=1,error=0),
                                       node("right",b,x=1,radius=1,error=0)]}
        blocked = select(h, VIEW, a["bytes"])
        self.assertEqual(names(blocked), ["base"])
        self.assertEqual(blocked["budget_blocked"], ["base"])
        same_bytes = a["bytes"]+b["bytes"]
        fine = select(h,VIEW,same_bytes)
        self.assertEqual(names(fine), ["left","right"])
        self.assertEqual(fine["pins"],[a,b])
        self.assertEqual(fine["bytes"],same_bytes)
        self.assertEqual(fine["covered_leaves"],2)
        self.assertEqual(fine,select({**h,"nodes":list(reversed(h["nodes"]))},VIEW,same_bytes))
        far = select(h,{**VIEW,"eye":[0,0,2000]},same_bytes)
        self.assertEqual(names(far),["base"])
        with self.assertRaises(Fault) as caught:
            select(h,VIEW,a["bytes"]-1)
        self.assertEqual(caught.exception.data["code"],"MR_VIRTUAL_GEOMETRY_BUDGET")

    def test_shared_pages_and_retry_after_reclaim(self):
        h = {"roots":["b","a"],"nodes":[node("a",page("a.json",25),error=10,children=("a1","a2")),
            node("a1",page("shared.json",35),radius=1,error=0),node("a2",page("shared.json",35),radius=1,error=0),
            node("b",page("b.json",25),error=5,children=("b1",)),node("b1",page("small.json",10),radius=1,error=0)]}
        r = select(h,VIEW,50)
        self.assertEqual(r["refined"],["b","a"])
        self.assertEqual(names(r),["a1","a2","b1"])
        self.assertEqual(r["bytes"],45)
        self.assertEqual(r["covered_leaves"],3)

    def test_invalid_hierarchy_and_page_identity(self):
        root = node("root",page("coarse.json",10),error=4,children=("child",))
        child = node("child",page("fine.json",10),radius=1,error=0)
        for mutation in ({"radius":4},{"error":4},{"children":["root"]},
                         {"page":page("coarse.json",11)}, {"page":page("../unlisted.json",5)}):
            with self.subTest(mutation=mutation), self.assertRaises(Fault):
                h = {"roots":["root"],"nodes":[copy.deepcopy(root),{**child,**mutation}]}
                select(h,VIEW,50)


if __name__ == "__main__":
    unittest.main()
