from pathlib import Path
import json
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_document import Fault
from mossrail_render3d_meshlet_draw import pack, select_gpu

IDENTITY = [1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1]


def geometry():
    m = json.loads((ROOT / "fixtures/workshop/scene-space-maquette.json").read_bytes())["meshes"][0]
    v, t = m["vertices"], m["triangles"]
    return v + [[x+8,y,z] for x,y,z in v], t + [[i+len(v) for i in f] for f in t]


class MeshletDraw(unittest.TestCase):
    def test_packed_indices_cover_source_and_actual_device_records(self):
        verts, triangles = geometry()
        packed = pack(verts, triangles)
        self.assertEqual(packed["vertices"], verts)
        self.assertEqual(len(packed["meshlets"]), 2)
        for span in packed["meshlets"]:
            a, n = span["first_index"], span["index_count"]
            self.assertEqual(packed["indices"][a:a+n], [i for source in span["source_triangles"] for i in triangles[source]])
        args = (packed, [[0,0,0],[-8,0,0],[0,0,5]], IDENTITY, [0,0,0], 100)
        actual = select_gpu(*args)
        self.assertEqual(actual["visible"], [[0,0],[1,1]])
        self.assertEqual(actual["records"], [[12,1,0,0,0],[0,0,12,0,0],
                                              [0,0,0,0,1],[12,1,12,0,1],
                                              [0,0,0,0,2],[0,0,12,0,2]])
        self.assertEqual(actual["records"], select_gpu(*args)["records"])
        far_eye = select_gpu(packed, [[0,0,0]], IDENTITY, [0,0,5], 1)
        self.assertEqual(far_eye["visible"], [])
        self.assertEqual([x[0] for x in far_eye["records"]], [0,0])

    def test_inconsistent_bounds_and_offset_are_invalid(self):
        packed = pack(*geometry())
        packed["meshlets"][0]["radius"] = 0
        with self.assertRaisesRegex(Fault, "enclose"):
            select_gpu(packed, [[0,0,0]], IDENTITY, [0,0,0], 100)
        packed = pack(*geometry())
        packed["meshlets"][1]["first_index"] = 9
        with self.assertRaisesRegex(Fault, "index span"):
            select_gpu(packed, [[0,0,0]], IDENTITY, [0,0,0], 100)


if __name__ == '__main__':
    unittest.main()
