"""MossVoxel: signed grid resampling, closed mesh sampling and crack-free chunk extraction."""
import argparse
import itertools
import json
import math
from pathlib import Path
import numpy as np
from mossrail_creative_rig3d import check,vec

OFF=np.array(list(itertools.product(range(2),repeat=3)),dtype=np.int32)
TETS=[]
for axes in itertools.permutations(range(3)):
    v=[0,0,0];groups=[0]
    for axis in axes:v[axis]=1;groups.append(4*v[0]+2*v[1]+v[2])
    TETS.append(groups)
EDGES=list(itertools.combinations(range(4),2))
class Grid:
    def __init__(self,shape,origin,step,data):
        self.shape=tuple(shape);self.origin=np.array(origin,dtype=float);self.step=step
        self.data=np.ascontiguousarray(data,dtype=np.float32).reshape(shape)
    def point(self,p):return self.origin+np.asarray(p)*self.step
    def sample(self,node):return float(self.data[node])

class Sparse:
    def __init__(self,grid,chunk,band):
        self.shape=grid.shape;self.origin=grid.origin;self.step=grid.step;self.chunk=chunk;self.band=np.float32(band)
        self.tiles={}
        for key in itertools.product(*(range(0,n,chunk) for n in self.shape)):
            a=grid.data[tuple(slice(x,x+chunk) for x in key)]
            if np.all(a>=band):continue
            self.tiles[tuple(x//chunk for x in key)]=np.float32(-band) if np.all(a<=-band) else np.clip(a,-band,band)
    def point(self,p): return self.origin+np.asarray(p)*self.step
    def sample(self,node):
        tile=self.tiles.get(tuple(x//self.chunk for x in node),self.band)
        return float(tile if np.isscalar(tile) else tile[tuple(x%self.chunk for x in node)])
    def window(self,bounds):
        a=np.full(tuple(h-l+1 for l,h in bounds),self.band,dtype=np.float32);c=self.chunk
        for key,tile in self.tiles.items():
            starts=[k*c for k in key]
            ov=[(max(l,k),min(h+1,k+c,n)) for (l,h),k,n in zip(bounds,starts,self.shape)]
            if any(l>=h for l,h in ov):continue
            a[tuple(slice(l-b,h-b) for (l,h),(b,_) in zip(ov,bounds))]=(
                tile if np.isscalar(tile) else tile[tuple(slice(l-k,h-k) for (l,h),k in zip(ov,starts))])
        return a
    def bytes(self):
        # Raw payload plus three int32 coordinates per stored brick; not Python RSS.
        return sum((4 if np.isscalar(x) else x.nbytes)+12 for x in self.tiles.values())

def primitive(spec,p,count=None):
    if count is None:count=[0]
    count[0]+=1;check(count[0]<=32,'SDF tree exceeds budget')
    op=spec['op']
    if op in ('union','intersect','subtract'):
        a,b=[primitive(spec[k],p,count) for k in ('a','b')]
        return np.minimum(a,b) if op=='union' else np.maximum(a,-b if op=='subtract' else b)
    q=p-np.array(vec(spec['center'],3))
    if op=='sphere':
        r=vec([spec['radius']],1)[0];check(r>0,'invalid sphere')
        return np.linalg.norm(q,axis=1)-r
    if op=='box':
        half=np.array(vec(spec['half'],3));check(np.all(half>0),'invalid box')
        d=np.abs(q)-half
        return np.linalg.norm(np.maximum(0,d),axis=1)+np.minimum(0,np.max(d,axis=1))
    raise ValueError('unknown SDF operation')

def mesh_sdf(src,p):
    v=np.array([vec(q,3) for q in src['vertices']],dtype=float)
    faces=src['triangles'];check(4<=len(faces)<=2048 and len(p)*len(faces)<=16_000_000,'mesh SDF operation budget exceeded')
    all_edges={}
    for f in faces:
        check(isinstance(f,list) and len(f)==3 and all(type(k) is int and 0<=k<len(v) for k in f) and len(set(f))==3,'invalid face')
        for a,b in zip(f,f[1:]+f[:1]):all_edges.setdefault(tuple(sorted((a,b))),[]).append((a,b))
    check(all(len(es)==2 and es[0]==es[1][::-1] for es in all_edges.values()),'SDF input must be oriented and closed')
    angular=np.zeros(len(p));best=np.full(len(p),np.inf)
    for i,j,k in faces:
        a,b,c=v[i],v[j],v[k];u=b-a;w=c-a;q=p-a;normal=np.cross(u,w);normal2=normal@normal
        check(normal2>1e-20,'degenerate input face')
        h=np.einsum('ij,j->i',q,normal);x=np.einsum('ij,j->i',q,u);y=np.einsum('ij,j->i',q,w)
        uu=u@u;ww=w@w;uw=u@w;alpha=(ww*x-uw*y)/normal2;beta=(uu*y-uw*x)/normal2
        inside=(alpha>=0)&(beta>=0)&(alpha+beta<=1)
        best=np.minimum(best,np.where(inside,h*h/normal2,np.inf))
        for x,y in ((a,b),(b,c),(c,a)):
            d=y-x;diff=p-x;t=np.clip(np.einsum('ij,j->i',diff,d)/(d@d),0,1)
            r=diff-t[:,None]*d;best=np.minimum(best,np.einsum('ij,ij->i',r,r))
        va,vb,vc=a-p,b-p,c-p
        A,B,C=[np.linalg.norm(q,axis=1) for q in (va,vb,vc)]
        pair=lambda x,y:np.einsum('ij,ij->i',x,y)
        angular+=2*np.arctan2(pair(va,np.cross(vb,vc)),A*B*C+pair(va,vb)*C+pair(vb,vc)*A+pair(vc,va)*B)
    return np.where(np.abs(angular)>2*np.pi,-np.sqrt(best),np.sqrt(best))

def sample(level,size,source,origin=None):
    check(type(level) is int and 4<=level<=72,'invalid sample grid resolution')
    size=vec([size],1)[0];check(size>0,'invalid domain size')
    o=np.array(vec(origin,3) if origin is not None else [-size/2]*3,dtype=float)
    step=size/(level-1);p=np.indices((level,)*3,dtype=float).reshape(3,-1).T*step+o
    value=mesh_sdf(source['mesh'],p) if 'mesh' in source else primitive(source,p)
    return Grid((level,)*3,o,step,value)

def extract(grid,extent=None):
    bounds=extent or [(0,n-1) for n in grid.shape]
    check(len(bounds)==3 and all(len(b)==2 and all(type(x) is int for x in b) and 0<=b[0]<=b[1]<n for b,n in zip(bounds,grid.shape)),'invalid cell extent')
    # Restrict expensive polygonization to cells whose signed corners straddle the surface.
    dense=grid.window(bounds) if isinstance(grid,Sparse) else grid.data[tuple(slice(l,h+1) for l,h in bounds)]
    cube=np.stack([dense[tuple(slice(int(i),h-l+int(i)) for (l,h),i in zip(bounds,o))] for o in OFF],axis=-1)
    mixed=(cube.min(axis=-1)<=0)&(cube.max(axis=-1)>0)
    vertices=[];faces=[];edge_ids={}
    for local in np.argwhere(mixed):
        at=local+np.asarray([b[0] for b in bounds]);c=[tuple(map(int,p)) for p in at+OFF]
        d=[float(x) or -1e-10 for x in cube[tuple(local)]]
        for tet in TETS:
            inside=[j for j in tet if d[j]<0];outside=[j for j in tet if d[j]>0]
            if not inside or not outside:continue
            ids=[]
            for i,j in EDGES:
                i,j=tet[i],tet[j]
                if (d[i]<0)==(d[j]<0):continue
                if c[j]<c[i]:i,j=j,i
                k=(c[i],c[j]);idx=edge_ids.get(k)
                if idx is None:
                    t=d[i]/(d[i]-d[j]);pt=grid.point(c[i])+t*(grid.point(c[j])-grid.point(c[i]))
                    idx=len(vertices);vertices.append(pt);edge_ids[k]=idx
                ids.append(idx)
            check(len(vertices)<=200000,'marching tetrahedra budget exceeded')
            p=np.array([vertices[i] for i in ids]);mid=p.mean(axis=0)
            direction=np.mean([c[j] for j in outside],axis=0)-np.mean([c[j] for j in inside],axis=0)
            axis=p[0]-mid;axis/=max(1e-30,np.linalg.norm(axis))
            normal=np.cross(p[1]-p[0],p[2]-p[0]);l=np.linalg.norm(normal)
            if l<1e-28:continue
            if normal@direction<0:normal=-normal
            perp=np.cross(normal/l,axis)
            order=np.argsort(np.arctan2((p-mid)@perp,(p-mid)@axis))
            ordered=[ids[x] for x in order]
            for j in range(1,len(ordered)-1):faces.append([ordered[0],ordered[j],ordered[j+1]])
    return {'vertices':[p.tolist() for p in vertices],'triangles':faces}
def run(d):
    g=sample(d['resolution'],d['size'],d['source'],d.get('origin'));s=d.get('sparse')
    if s:
        c=s['chunk'];band=s['band']
        check(type(c) is int and 2<=c<=32 and g.step*math.sqrt(3)<=band<=d['size'],'invalid sparse band or brick size')
        model=Sparse(g,c,band)
    else:model=g
    return {'mesh':extract(model,d.get('extent')),'dimensions':g.shape,'spacing':g.step,
            'dense_bytes':g.data.nbytes,'sparse_bytes':model.bytes() if s else None,
            'stored_bricks':len(model.tiles) if s else None}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    try:
        check(a.input.stat().st_size<=8*1024*1024,'input size exceeded')
        b=json.dumps(run(json.loads(a.input.read_text())),allow_nan=False,separators=(',',':'))
        with a.output.open('x') as f:f.write(b+'\n')
    except (ValueError,KeyError,TypeError,OSError) as e:p.exit(2,'MossVoxel: '+str(e)+'\n')
