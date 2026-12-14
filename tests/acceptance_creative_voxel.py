import argparse,collections,json,math,subprocess,sys,tempfile
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_creative_voxel import sample,Sparse,extract,mesh_sdf
a=argparse.ArgumentParser();a.add_argument('--evidence',type=Path,required=True);n=a.parse_args()
sphere={'op':'sphere','center':[.025,-.021,.037],'radius':.73}
def error(m):
    return max(abs(math.dist(v,sphere['center'])-sphere['radius']) for v in m['vertices'])
g0=sample(17,3.4,sphere);coarse=extract(g0)
g=sample(33,3.4,sphere);s=Sparse(g,6,.2);m=extract(s)
assert error(m)<error(coarse)*.35 and s.bytes()<g.data.nbytes*.55
i=16;edge=g.point([i,0,0])[0]
left,right=[extract(s,[(l,h),(0,32),(0,32)]) for l,h in [(0,i),(i,32)]]
def common(m):
    return {tuple(v) for v in m['vertices'] if abs(v[0]-edge)<1e-13}
both=common(left);assert len(both)>30 and both==common(right)==common(m)
E=collections.Counter(tuple(sorted((a,b))) for f in m['triangles'] for a,b in zip(f,f[1:]+f[:1]))
assert set(E.values())=={2}
v=np.asarray(m['vertices']);F=v[m['triangles']];normals=np.cross(F[:,1]-F[:,0],F[:,2]-F[:,0])
assert np.min(np.sum(normals*(F.mean(1)-sphere['center']),axis=1))>0
cube={'vertices':[[i,j,k] for i,j,k in [(0,0,0),(1,0,0),(1,1,0),(0,1,0),(0,0,1),(1,0,1),(1,1,1),(0,1,1)]],
      'triangles':[[0,2,1],[0,3,2],[4,5,6],[4,6,7],[0,1,5],[0,5,4],[1,2,6],[1,6,5],[2,3,7],[2,7,6],[3,0,4],[3,4,7]]}
q=mesh_sdf(cube,np.array([[.5,.5,.5],[1.3,1.4,.5],[2,.5,.5]]));assert np.allclose(q,[-.5,.5,1])
a={'op':'box','center':[0,0,0],'half':[.95]*3}
cut={'op':'subtract','a':a,'b':sphere}
assert sample(9,3.4,cut).data[4,4,4]>0 and sample(9,3.4,a).data[4,4,4]<0
with tempfile.TemporaryDirectory() as t:
    p=Path(t)/'i.json';r=Path(t)/'o.json'
    p.write_text(json.dumps({'resolution':15,'size':2.3,'origin':[-.57]*3,'source':{'mesh':cube},'sparse':{'chunk':4,'band':.29}}))
    subprocess.run([sys.executable,str(ROOT/'tools/mossrail_creative_voxel.py'),str(p),str(r)],check=True)
    v=json.loads(r.read_text())['mesh']['vertices']
    assert max(min(abs(x-d) for x in p for d in (0,1)) for p in v)<.09
result={'section':138,'coarse_error':error(coarse),'fine_error':error(m),'dense_bytes':g.data.nbytes,'sparse_bytes':s.bytes(),
        'exact_boundary_points':len(both),'closed_triangles':len(m['triangles']),'mesh_roundtrip':True}
n.evidence.write_text(json.dumps(result,indent=2)+'\n');print(result)
