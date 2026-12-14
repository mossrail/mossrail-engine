"""Validate three CSG operations, contacts, thin slivers and explicit repair."""
import argparse,io,subprocess,sys,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import decode,encode,sha
PLAN='fixtures/studio-grade/mesh-csg/technical-solids.json'
def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path);a=p.parse_args()
    q=subprocess.run([sys.executable,'tools/mossrail_creative_csg.py','--job',PLAN,'--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=35)
    z=zipfile.ZipFile(io.BytesIO(q.stdout));assert z.testzip() is None;r=decode(z.read('report.json'))
    expected={'union':12,'intersection':4,'difference':4,'coplanar-touch':16,'thin-difference':.00008,'hole-weld':8}
    for k,v in expected.items():
        row=r['results'][k]
        assert abs(row['volume']-v)<1e-6 and row['topology']['boundary_edges']==0 and row['topology']['orientation_conflicts']==0
        assert sha(z.read(k+'.mesh.json'))==row['sha256']
    assert r['results']['hole-weld']['welded_or_removed_vertices']==1
    assert r['results']['hole-weld']['input_boundary_edges_after_weld']==4
    assert set(r['refused'])=={'degenerate'}
    a1,b,c=r['orientation_probes']
    assert a1['sign']==0 and a1['high_precision_used'] and b['sign']==-1 and b['near_within_tolerance']
    assert c['sign']==-1 and not c['high_precision_used']
    bv=r['bvh'];assert bv['tested_nonadjacent_pairs']==3 and bv['total_possible_pairs']==120
    assert bv['degenerate_faces']==[3] and bv['face_witnesses']['crossing'] and bv['face_witnesses']['coplanar_overlap']
    if a.evidence:a.evidence.mkdir(parents=True,exist_ok=True);(a.evidence/'csg-proof.zip').write_bytes(q.stdout)
    sys.stdout.buffer.write(encode({'verified':True,'csg_volumes':{k:v['volume'] for k,v in r['results'].items()},
                                   'degenerate_refused':True,'coplanar_and_crossing_detected':True,
                                   'bvh_candidates':3,'all_pair_count':120,'weld_and_hole_fill':True}))
if __name__=='__main__':main()
