from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from mossrail_document import Fault, Workspace
from mossrail_render3d_mesh_stream import Stream


class MeshStreaming(unittest.TestCase):
    def setUp(self):
        self.folder=self.enterContext(TemporaryDirectory())
        self.path=Path(self.folder)
        self.w=self.enterContext(Workspace(self.path,self.path/"engine",read_only=True))
        original=json.loads((ROOT/"fixtures/workshop/scene-space-maquette.json").read_text())["meshes"][0]
        self.records={}
        for id,n in (("A",4),("B",2),("C",1)):
            raw=(json.dumps({"schema":"mossrail.mesh-page/v1","vertices":original["vertices"],
                             "triangles":original["triangles"][:n]},separators=(",",":"))+"\n").encode()
            name=id+".json"
            (self.path/name).write_bytes(raw)
            self.records[id]={"path":name,"sha256":sha256(raw).hexdigest(),"bytes":len(raw)}
        self.ids={k:v["sha256"] for k,v in self.records.items()}
        self.spec={"pages":list(self.records.values()),"budget_bytes":218,
                   "meshes":[{"id":"feature","levels":[self.ids["A"],self.ids["C"]]},
                             {"id":"base","levels":[self.ids["B"]]}],
                   "steps":[["feature"],["base","feature"]]}

    def test_exact_budget_eviction_read_reuse_and_failed_publication(self):
        s=Stream(self.w,self.spec)
        start=s.snapshot()
        a=s.step(["feature"],start["revision"])
        self.assertEqual(a["loaded"],[self.ids["A"]])
        self.assertEqual(len(s.geometry("feature")["triangles"]),4)
        with self.assertRaises(Fault): s.step(["base"],start["revision"])
        self.assertEqual(s.snapshot()["revision"],a["revision"])
        b=s.step(["base","feature"],a["revision"])
        self.assertEqual(b["resident_bytes"],218)
        self.assertEqual(b["evicted"],[self.ids["A"]])
        self.assertEqual(b["active"]["feature"]["fallback_reasons"],["budget"])
        self.assertEqual(len(s.geometry("feature")["triangles"]),1)
        c=s.step(["base","feature"],b["revision"])
        self.assertEqual(set(c["reused"]),{self.ids["B"],self.ids["C"]})
        self.assertEqual(c["loaded"],[])
        d=s.step(["feature"],c["revision"])
        (self.path/"C.json").write_bytes(b" "*self.records["C"]["bytes"])
        with self.assertRaises(Fault) as exc:
            s.step(["base","feature"],d["revision"])
        self.assertEqual(exc.exception.data["code"],"MR_MESH_STREAM_PIN")
        self.assertEqual(s.snapshot()["revision"],d["revision"])

    def test_missing_page_can_fall_back_but_symlink_cannot(self):
        p=self.path/"A.json"
        p.unlink()
        s=Stream(self.w,self.spec)
        out=s.step(["feature"],s.snapshot()["revision"])
        self.assertEqual(out["missing"],[self.ids["A"]])
        self.assertEqual(out["active"]["feature"]["level"],1)
        p.symlink_to("C.json")
        s=Stream(self.w,self.spec)
        rev=s.snapshot()["revision"]
        with self.assertRaises(Fault) as exc: s.step(["feature"],rev)
        self.assertEqual(exc.exception.data["code"],"MR_MESH_STREAM_PATH")
        self.assertEqual(s.snapshot()["revision"],rev)


if __name__=="__main__":
    unittest.main()
