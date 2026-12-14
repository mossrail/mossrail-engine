"""Check masked dense sculpt, symmetric stroke, local undo and unmasked remesh."""
import argparse,io,subprocess,sys,zipfile
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import decode,encode
from mossrail_creative_sculpt import geometry,multires,neighbors,dab,voxel
PLAN='fixtures/studio-grade/mosssculpt/dense-sculpt.json'
def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path);a=p.parse_args()
    q=subprocess.run([sys.executable,'tools/mossrail_creative_sculpt.py','--job',PLAN,'--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=28)
    z=zipfile.ZipFile(io.BytesIO(q.stdout));r=decode(z.read('report.json'))
    d=decode((ROOT/PLAN).read_bytes());v,f=geometry(d['mesh']);mask=v[:,2]<d['mask_below_z']
    v,f,mask=multires(v,f,mask);saved=v[mask].copy()
    sculpt=np.array(decode(z.read('sculpt-mesh.json'))['vertices'])
    assert np.array_equal(sculpt[:len(v)][mask],saved)
    assert r['final']['triangles']==14912 and r['dynamic_splits']==32 and r['protected_vertices']==3393
    assert r['masked_positions_exact'] and r['local_undo_redo_exact']
    assert all(s['changed_vertices']>0 and s['elapsed_ns']>0 for s in r['strokes']) and len(r['strokes'])==8
    assert r['voxel_unmasked_copy']['triangles']<r['final']['triangles'] and not r['voxel_unmasked_copy']['nonmanifold_edges']
    assert r['p95_stroke_ns']<500_000_000 and r['delta_storage_bytes']<1048576
    # An analytic pair proves the symmetry mapping independently of neighborhoods.
    pair=np.array([[.5,.2,.3],[-.5,.2,.3],[.1,.2,.3]],dtype=float);empty=np.empty((0,3),dtype=int)
    mm=np.array([False,False,True]);before=pair.copy()
    dab(pair,empty,mm,[np.array([],dtype=int)]*3,{'mode':'grab','center':[.5,.2,.3],'normal':[0,0,1],
        'drag':[.2,.05,0],'radius':.2,'strength':.25,'symmetry':'x'})
    assert np.allclose(pair[0]*[-1,1,1],pair[1]) and np.array_equal(pair[2],before[2])
    try:voxel(v,f,.12,mask)
    except ValueError as e:assert 'unmasked' in str(e)
    else:raise AssertionError('Global remesh ignored user mask.')
    if a.evidence:a.evidence.mkdir(parents=True,exist_ok=True);(a.evidence/'sculpt-proof.zip').write_bytes(q.stdout)
    sys.stdout.buffer.write(encode({'verified':True,'triangles':r['final']['triangles'],'protected_vertices':r['protected_vertices'],
        'brushes':8,'localized_undo_exact':True,'dynamic_splits':32,'voxel_copy_closed':True,
        'latency_p95_stroke_ns':r['p95_stroke_ns'],'mesh_arrays_bytes':r['mesh_arrays_bytes'],
        'process_peak_rss_bytes':r['peak_process_rss_bytes']}))
if __name__=='__main__':main()
