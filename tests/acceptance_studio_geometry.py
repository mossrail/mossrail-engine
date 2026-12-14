"""Validate/export a modular arch and import it through the compiled runtime."""
import hashlib
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
JOB='fixtures/studio-grade/geometry/courtyard-arch.json'
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_studio_geometry_audit import audit,weld


def test(captures):
    p=subprocess.run([sys.executable,'tools/mossrail_studio_geometry.py','--job',JOB,'--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=45)
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        r=json.loads(z.read('review.json'))
        assert r['source_units_to_m']==0.01 and r['pivot_source_units']==[0,0,0]
        assert len(r['collider_aabbs'])==4
        geom=r['modular_audit']; topo=r['positional_topology']; bake=r['normal_bake']
        assert geom['triangles']==r['native_gltf']['triangle_count']==96
        assert geom['aabb']=={'min':[-1.55,0.,-.56],'max':[1.55,2.54,.56]}
        assert not any(topo[k] for k in ('boundary_edges','non_manifold_edges','winding_conflicts'))
        assert all(v is not None for v in geom['normals']+geom['tangents_xyzw']+geom['texels_per_unit'])
        assert bake['ok'] and 10000<bake['baked_pixels']<128**2 and not bake['competing_interior_pixels']
        assert [x['face_count'] for x in r['lod']['levels']]==[96,84,48]
        assert r['native_lods']['far']['triangle_count']==48
        assert r['usd_source']['meters_per_unit']==0.01 and r['usd_source']['up_axis']=='Z'
        assert r['native_usd_converted']['triangle_count']==4
        assert r['native_usd_converted']['source_bounds']['max'][1]==2.0
        names=[f'modular/angle-{i:02d}.png' for i in range(8)]
        masks=[]
        for name in names:
            im=Image.open(io.BytesIO(z.read(name))).convert('RGBA')
            assert im.size==(96,96) and im.getbbox()
            masks.append(hashlib.sha256(im.tobytes()).hexdigest())
        assert len(set(masks))>=4
        normals=Image.open(io.BytesIO(z.read('object-normals.png'))).convert('RGBA')
        assert hashlib.sha256(normals.tobytes()).hexdigest()==bake['rgba_sha256']
        outnames=['modular/views.png','from-usd/views.png','object-normals.png']
        if captures:
            captures.mkdir(parents=True,exist_ok=True)
            for name in outnames:
                (captures/name.replace('/','-')).write_bytes(z.read(name))
        # The third face incident to the same edge is a topology counterexample,
        # not a deliverable mesh. Weld separately exercises actual deduplication.
        toy={'positions':[[0,0,0],[1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,0]],
             'uv':[[0,0],[1,0],[0,1],[1,1],[.4,.3],[0,0]],
             'triangles':[[0,1,2],[1,0,3],[0,1,4],[5,1,2]]}
        w=weld(toy,0)
        assert len(w['mesh']['positions'])==5 and len(w['mesh']['triangles'])==3
        assert [0,1] in audit(w['mesh'],(128,128))['non_manifold_edges']
        return {**r,'turntable_rgba_hashes':masks,'negative_non_manifold_detected':True}


if __name__=='__main__':
    print(json.dumps(test(Path(sys.argv[1]) if len(sys.argv)==2 else None),ensure_ascii=False,indent=2))
