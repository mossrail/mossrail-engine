"""Exercise each edit, UV invariants, closed meshes, and native glTF import."""
import argparse,io,subprocess,sys,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import decode,encode,sha
from mossrail_creative_mesh import topology
PLAN='fixtures/studio-grade/mossmesh/operations.json'
def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path);a=p.parse_args()
    q=subprocess.run([sys.executable,'tools/mossrail_creative_mesh.py','--job',PLAN,'--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=35)
    z=zipfile.ZipFile(io.BytesIO(q.stdout));assert z.testzip() is None;d=decode(z.read('report.json'))
    expected={'extrude':10,'inset':10,'bevel':8,'bridge':6,'merge':1,'dissolve':6,'knife':7,
              'loop':10,'triangles':12,'subdivision':24,'snap':6}
    assert {k:v['steps'][-1]['faces'] for k,v in d['cases'].items()}==expected
    for k,case in d['cases'].items():
        t=case['steps'][-1];b=z.read(f'meshes/{k}-00.json');assert sha(b)==t['sha256']
        assert topology(decode(b))=={a:t[a] for a in topology(decode(b))}
        for key in ('nonmanifold_edges','disconnected_vertex_fans','orientation_conflicts','degenerate_faces','collapsed_uv_faces'):assert t[key]==0
        assert (t['boundary_edges'],t['euler'])==((4,1) if k=='merge' else (0,2))
    assert d['cases']['bridge']['before']['boundary_edges']==8
    assert d['cases']['subdivision']['steps'][0]['vertices']==26
    snap=decode(z.read('meshes/snap-00.json'))
    assert [1.,1.,1.] in snap['vertices'] and not any(.91<x[0]<.93 for x in snap['vertices'])
    imports={k['case']:k['triangles'] for k in d['native_imports']}
    assert imports=={'triangles':12}
    if a.evidence:a.evidence.mkdir(parents=True,exist_ok=True);(a.evidence/'mesh-proof.zip').write_bytes(q.stdout)
    sys.stdout.buffer.write(encode({'verified':True,'operation_cases':11,'closed_manifold_cases':10,'uv_and_winding_preserved':True,
                                   'subdivision_faces':24,'native_triangle_import':12,'tested_open_boundaries':True}))
if __name__=='__main__':main()
