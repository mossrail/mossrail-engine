"""Check guide preservation and measured deviation of two reduced LODs."""
import argparse,io,subprocess,sys,zipfile
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import decode,encode
from mossrail_creative_sculpt import geometry
from mossrail_creative_retopology import edges
JOB='fixtures/studio-grade/retopology/guided-ellipsoid.json'
def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path);a=p.parse_args()
    q=subprocess.run([sys.executable,'tools/mossrail_creative_retopology.py','--job',JOB,'--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=20)
    z=zipfile.ZipFile(io.BytesIO(q.stdout));r=decode(z.read('report.json'));job=decode((ROOT/JOB).read_bytes())
    v,_,=geometry(job['mesh']);assert r['source']['triangles']==528 and [x['triangles'] for x in r['lods']]==[370,252]
    assert r['remesh']['splits']==36 and r['remesh']['max_projection_correction']<.002
    for j,x in enumerate(r['lods'],1):
        d=decode(z.read(f'lod-{j}.json'));vs=np.array(d['vertices']);f=np.array(d['triangles'])
        assert np.array_equal(v[job['guide']],vs[x['guide_vertices']])
        e,_,_=edges(f);k=x['guide_vertices']
        assert all(tuple(sorted((u,v))) in e for u,v in zip(k,k[1:]+k[:1]))
        assert min(x['silhouette_iou'])>.95 and x['sampled_projection_max']<.05
        assert x['pose_displacement_error_p95']<.005 and x['triangle_quality_p10']>.65
        assert np.max(np.abs(np.array(d['skin_weights']).sum(1)-1))<1e-9
    if a.evidence:a.evidence.mkdir(parents=True,exist_ok=True);(a.evidence/'retopo-proof.zip').write_bytes(q.stdout)
    sys.stdout.buffer.write(encode({'verified':True,'source_triangles':528,'lod_triangles':[370,252],
         'guide_loop_preserved':True,'sampled_max_deviation':r['lods'][1]['sampled_projection_max'],
         'worst_silhouette_iou':min(r['lods'][1]['silhouette_iou']),'pose_p95_error':r['lods'][1]['pose_displacement_error_p95'],
         'projected_refinement_splits':36}))
if __name__=='__main__':main()
