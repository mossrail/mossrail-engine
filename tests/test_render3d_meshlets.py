import copy
import json
from math import dist
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_document import Fault
from mossrail_render3d_meshlets import flatten, partition, select, select_meshes


def fixture():
    return json.loads((ROOT / "fixtures/workshop/scene-space-maquette.json").read_bytes())


class Meshlets(unittest.TestCase):
    def test_lossless_coverage_and_bounds(self):
        mesh = fixture()["meshes"][0]
        vertices, faces = mesh["vertices"], mesh["triangles"]
        p = partition(vertices, faces, 4, 2)
        self.assertEqual(len(p), 2)
        self.assertEqual(p, partition(vertices, faces, 4, 2))
        for row in p:
            self.assertLessEqual(len(row["vertex_indices"]), 4)
            self.assertLessEqual(len(row["triangles"]), 2)
            for v in row["vertex_indices"]:
                self.assertLessEqual(dist(row["center"], vertices[v]), row["radius"])
        expected = [vertices[i] for face in faces for i in face]
        self.assertEqual(flatten(vertices, p[::-1], expected_triangles=len(faces)), expected)
        self.assertEqual(len(flatten(vertices, p[:1], complete=False)), 6)
        with self.assertRaisesRegex(Fault, "missing source IDs"):
            flatten(vertices, p[:1], expected_triangles=len(faces))

    def test_strict_index_validation(self):
        mesh = fixture()["meshes"][0]
        for bad in ([0, 1, 91], [False, 1, 2], [0, 1, 1]):
            with self.assertRaises(Fault):
                partition(mesh["vertices"], [bad])
        p = partition(mesh["vertices"], mesh["triangles"], 4, 2)
        with self.assertRaisesRegex(Fault, "Duplicate"):
            flatten(mesh["vertices"], [p[0], p[0]], complete=False)

    def test_authored_hlod_preserves_group_extent(self):
        maquette = fixture()
        low = maquette["meshes"][0]
        v = copy.deepcopy(low["vertices"])
        midpoint = {}
        def mid(a, b):
            key = tuple(sorted((a,b)))
            if key not in midpoint:
                midpoint[key] = len(v)
                v.append([(x+y)/2 for x,y in zip(v[a],v[b])])
            return midpoint[key]
        subdivided = []
        for a,b,c in low["triangles"]:
            ab, bc, ca = mid(a,b), mid(b,c), mid(c,a)
            subdivided += [[a,ab,ca],[ab,b,bc],[ca,bc,c],[ab,bc,ca]]
        maquette["meshes"].extend({"vertices":v,"triangles":tri,"material":"stone"}
                                   for tri in (subdivided[:8], subdivided[8:]))
        levels = [{"min_distance":0,"parts":[1,2]},{"min_distance":10,"parts":[0]}]
        self.assertEqual(select(levels, 9.99)["parts"], [1,2])
        near = select_meshes(maquette, levels, 9.99)
        far = select_meshes(maquette, levels, 10)
        self.assertEqual(near["bounds"], far["bounds"])
        self.assertEqual((near["triangle_count"], far["triangle_count"]), (16,4))
        self.assertEqual(far["parts"], [0])
        self.assertFalse(any(0 == i for i in near["parts"]))
        low["vertices"][3][1] += 1
        with self.assertRaisesRegex(Fault, "extent tolerance"):
            select_meshes(maquette, levels, 10)


if __name__ == '__main__':
    unittest.main()
