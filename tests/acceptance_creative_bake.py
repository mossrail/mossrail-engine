"""Validate analytical maps, tangent convention, occluder AO, and cage failures."""
import argparse,io,subprocess,sys,zipfile
from copy import deepcopy
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import decode,encode,sha
from mossrail_creative_bake import run,tangent
PLAN='fixtures/studio-grade/mossbake/analytic-high-low.json'
def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path);a=p.parse_args()
    q=subprocess.run([sys.executable,'tools/mossrail_creative_bake.py','--job',PLAN,'--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=20)
    z=zipfile.ZipFile(io.BytesIO(q.stdout));r=decode(z.read('report.json'))
    assert r['covered_texels']==r['projection_hits']==900 and r['misses']==0
    assert r['thickness_without_exit']==0 and r['padded_texels']>0
    assert max(abs(y-.15) for y in r['hit_distance_range'])<1e-9
    assert r['bvh_triangle_tests']<r['naive_triangle_tests']/5
    assert len(r['map_hashes'])==9
    for k,v in r['map_hashes'].items():assert sha(z.read(k))==v
    values=np.load(io.BytesIO(z.read('channels-linear.npy')),allow_pickle=False)
    center=values[20,20]
    assert np.allclose(center[:3],[.5,.5,1.]) and abs(center[3]-1)<1e-8
    assert abs(center[7]-1)<1e-8 and abs(center[8]-4/255)<1e-8 and abs(center[9]-.7)<1e-7
    assert abs(center[4]-.4)<1e-6 and 0<center[10]<1
    d=decode((ROOT/PLAN).read_bytes())
    broken=deepcopy(d);broken['cage']['offsets']=[.1]*4
    rr,n=run(broken)
    assert rr['misses']==900 and not rr['projection_hits'] and not rr['padded_texels']
    b=Image.open(io.BytesIO(n['projection-errors.png']));assert b.getpixel((20,20))==(255,0,0)
    # Add an occluder above the projection origin but within the AO hemisphere.
    oc=deepcopy(d);high=oc['high'];base=len(high['vertices'])
    extra=[[.26+.48*x,.26+.48*y,.38+.04*((z+.5)/.7)] for x,y,z in high['vertices']]
    fs=[[i+base for i in t] for t in high['triangles']]
    high['vertices'].extend(extra);high['triangles'].extend(fs);high['material_ids'].extend([1]*len(fs))
    rr,n=run(oc);ocv=np.load(io.BytesIO(n['channels-linear.npy']),allow_pickle=False)
    assert rr['projection_hits']==900 and np.any(ocv[10:30,10:30,3]<1)
    assert np.allclose(ocv[10:30,10:30,9],.7,atol=1e-6)
    P=np.array([[0,0,0],[1,0,0],[0,1,0]],dtype=float)
    T,B=tangent(P,np.array([[0,0],[1,0],[0,1]]),np.array([0,0,1.]))
    assert np.allclose(T,[1,0,0]) and np.allclose(B,[0,1,0])
    T2,B2=tangent(P,np.array([[1,0],[0,0],[1,1]]),np.array([0,0,1.]))
    assert np.allclose(T2,[-1,0,0]) and np.allclose(B2,[0,1,0])
    if a.evidence:a.evidence.mkdir(parents=True,exist_ok=True);(a.evidence/'bake-proof.zip').write_bytes(q.stdout)
    sys.stdout.buffer.write(encode({'verified':True,'maps':7,'projection_hits':900,'intentional_bad_cage_misses':900,
       'thickness_matches_0_7':True,'occluder_reduced_ao':True,'mirrored_uv_tangent_verified':True,
       'bvh_tests':r['bvh_triangle_tests'],'all_pair_test_bound':r['naive_triangle_tests']}))
if __name__=='__main__':main()
