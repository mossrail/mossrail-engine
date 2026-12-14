"""MossBake: deterministic cage rays for high-to-low material maps."""
import argparse,io,math,sys,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt
from mossrail_document import decode,encode,sha
from mossrail_creative_texture import raster,norm
from mossrail_creative_csg import leaf_bounds,bvh

MAPS=('normal','ao','curvature','position','id','thickness','lighting')
def need(x,m):
    if not x:raise ValueError(m)
def keys(x,k):return type(x) is dict and x.keys()==set(k)
def num(x,a,b):return type(x) in (float,int) and math.isfinite(x) and a<=x<=b
def integer(x,a,b):return type(x) is int and a<=x<=b
def vec(v,k,a,b):return type(v) is list and len(v)==k and all(num(i,a,b) for i in v)
def geom(m,high):
    need(keys(m,('vertices','triangles','material_ids') if high else ('vertices','triangles','uv'))
         and type(m['vertices']) is list and 3<=len(m['vertices'])<=4096
         and all(vec(p,3,-1000,1000) for p in m['vertices']) and type(m['triangles']) is list
         and 1<=len(m['triangles'])<=1024 and all(type(q) is list and len(q)==3 and len(set(q))==3 and
                  all(integer(i,0,len(m['vertices'])-1) for i in q) for q in m['triangles']),'Invalid reference mesh.')
    v,f=np.array(m['vertices'],dtype=float),np.array(m['triangles'],dtype=int)
    t=v[f];direct=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
    need(np.linalg.norm(direct,axis=1).min()>1e-9,'Reference mesh has degenerate triangles.')
    if high:need(type(m['material_ids']) is list and len(m['material_ids'])==len(f) and all(integer(v,0,254) for v in m['material_ids']),
                'Material IDs need one bounded value per high face.')
    else:need(type(m['uv']) is list and len(m['uv'])==len(f) and all(type(t) is list and len(t)==3 and
               all(vec(q,2,0,1) for q in t) for t in m['uv']),'Bake mesh needs UV for every corner.')
    return v,f,t,norm(direct)
class Rays:
    def __init__(self,tri,e):
        self.tri=tri;self.e=e;self.box=[leaf_bounds(t) for t in tri]
        self.root=bvh(list(range(len(tri))),self.box);self.tests=0;self.rays=0
        self.d1=tri[:,1]-tri[:,0];self.d2=tri[:,2]-tri[:,0]
    def slab(self,o,d,b,far):
        lo,hi=0.,far
        for j,(a,z) in enumerate(b):
            if abs(d[j])<1e-14:
                if o[j]<a-self.e or o[j]>z+self.e:return False
            else:
                x,y=(a-self.e-o[j])/d[j],(z+self.e-o[j])/d[j]
                lo=max(lo,min(x,y));hi=min(hi,max(x,y))
                if lo>hi:return False
        return True
    def cast(self,o,d,far,ignore=None):
        self.rays+=1;best=None;nearest=far;stack=[self.root]
        while stack:
            box,ids,l,r=stack.pop()
            if not self.slab(o,d,box,nearest):continue
            if ids is None:stack.extend([r,l]);continue
            for i in ids:
                if i==ignore or not self.slab(o,d,self.box[i],nearest):continue
                self.tests+=1
                AB=self.d1[i];AC=self.d2[i];X=np.cross(d,AC);denom=np.dot(AB,X)
                if abs(denom)<self.e:continue
                V=o-self.tri[i,0];u=np.dot(V,X)/denom;Y=np.cross(V,AB);v=np.dot(d,Y)/denom
                if u<-self.e or v<-self.e or u+v>1+self.e:continue
                hit=np.dot(AC,Y)/denom
                if self.e<hit<=nearest:
                    if best is None or hit<nearest or i<best[0]:best=(i,hit,u,v);nearest=hit
        return best
def tangent(tri,uv,N):
    a,b=tri[1:]-tri[0];u,v=uv[1:]-uv[0];den=u[0]*v[1]-v[0]*u[1]
    need(abs(den)>1e-9,'UV tangent singularity.')
    t=(a*v[1]-b*u[1])/den;T=norm(t-N*np.dot(N,t))
    return T,np.cross(N,T)*math.copysign(1,den)
def pack(arr):
    z=io.BytesIO();a=np.uint8(np.rint(np.clip(arr,0,1)*255))
    if a.shape[2]==1:a=a[:,:,0]
    Image.fromarray(a).save(z,format='PNG');return z.getvalue()
def run(d):
    need(keys(d,('high','low','size','cage','epsilon','ao_rays','ao_distance','padding_px','light'))
      and integer(d['size'],16,128) and num(d['epsilon'],1e-9,.001) and integer(d['ao_rays'],2,12)
      and num(d['ao_distance'],.001,10) and integer(d['padding_px'],0,16)
      and vec(d['light'],3,-1,1) and np.linalg.norm(d['light'])>1e-8,'Invalid bake job.')
    e=d['epsilon'];S=d['size'];high=d['high'];low=d['low']
    hv,hf,ht,hn=geom(high,True);lv,lf,lt,ln=geom(low,False);uv=np.array(low['uv'])
    cage=d['cage'];need(keys(cage,('offsets','max_ray','thickness_max')) and type(cage['offsets']) is list
                  and len(cage['offsets'])==len(lv) and all(num(x,0,2) for x in cage['offsets'])
                  and num(cage['max_ray'],.001,10) and num(cage['thickness_max'],.001,15),'Invalid low-to-high projection cage.')
    ids,bc,bad=raster(uv*S,None,(S,S),uv_mode=True);need(bad==0,'Bake UVs overlap in area.')
    covered=ids>=0;covered_n=int(covered.sum());need(covered_n>0 and covered_n*(d['ao_rays']+2)<=150000,'Ray budget exceeded.')
    tans=[tangent(t,a,N) for t,a,N in zip(lt,uv,ln)]
    neigh=[[] for _ in hv]
    for fi,face in enumerate(hf):
        for q in face:neigh[q].append(fi)
    cv=np.array([float(np.mean(1-np.clip(hn[q]@norm(np.sum(hn[q],axis=0)),-1,1))) if q else 0 for q in neigh])
    ray=Rays(ht,e);iids=np.array(high['material_ids']);down=np.array(cage['offsets'])
    L=norm(np.array(d['light']));bbox=hv.min(0);span=np.maximum(1e-9,hv.max(0)-bbox)
    vals=np.zeros((S,S,11));times=[];good=np.zeros_like(covered);zero=0;backface=0
    for y,x in zip(*np.nonzero(covered)):
        fi=ids[y,x];u=bc[y,x];p=u@lt[fi];N=ln[fi];origin=p+N*np.dot(u,down[lf[fi]])
        r=ray.cast(origin,-N,cage['max_ray'])
        if r is None:continue
        j,t,a,b=r;P=origin-N*t;Q=hn[j]
        if np.dot(N,Q)<=e:backface+=1;continue
        good[y,x]=True;times.append(t)
        T,B=tans[fi];normal=np.array([np.dot(T,Q),np.dot(B,Q),np.dot(N,Q)])
        aux=np.array([0,1.,0]) if abs(Q[1])<.85 else np.array([1.,0,0])
        U=norm(np.cross(aux,Q));V=np.cross(Q,U)
        blocked=0
        for k in range(d['ao_rays']):
            f=(k+.5)/d['ao_rays'];theta=k*2.399963229728653;radius=math.sqrt(f)
            direction=U*(radius*math.cos(theta))+V*(radius*math.sin(theta))+Q*math.sqrt(1-f)
            blocked+=ray.cast(P+Q*e*8,direction,d['ao_distance'],ignore=j) is not None
        ao=1-blocked/d['ao_rays']
        thickness=ray.cast(P-Q*e*8,-Q,cage['thickness_max'],ignore=j)
        if thickness is None:zero+=1
        vals[y,x,:]=[*((normal+1)*.5),ao,np.dot([1-a-b,a,b],cv[hf[j]]),*((P-bbox)/span),
            (iids[j]+1)/255,0 if thickness is None else (thickness[1]+8*e)/cage['thickness_max'],
            ao*(.15+.85*max(0,np.dot(Q,L)))]
    if np.any(good):
        dist,where=distance_transform_edt(~good,return_indices=True)
        fill=(dist<=d['padding_px'])&(~covered)
        vals[fill]=vals[where[0][fill],where[1][fill]]
    else:fill=np.zeros_like(good)
    files={}
    for name,k in zip(MAPS,(slice(0,3),slice(3,4),slice(4,5),slice(5,8),slice(8,9),slice(9,10),slice(10,11))):
        files[name+'.png']=pack(vals[:,:,k])
    files['projection-errors.png']=pack(np.dstack((covered&~good,good,np.zeros_like(good))).astype(float))
    b=io.BytesIO();np.save(b,vals.astype('<f4'),allow_pickle=False);files['channels-linear.npy']=b.getvalue()
    return {'schema':'mossrail.mossbake/v1','size':S,'covered_texels':covered_n,'projection_hits':int(good.sum()),
            'misses':covered_n-int(good.sum()),'rejected_backfaces':backface,'padded_texels':int(fill.sum()),
            'thickness_without_exit':zero,'ray_count':ray.rays,'bvh_triangle_tests':ray.tests,
            'naive_triangle_tests':ray.rays*len(ht),'hit_distance_range':None if not times else [min(times),max(times)],
            'map_hashes':{k:sha(v) for k,v in files.items()},'thickness_normalization':cage['thickness_max'],
            'position_bbox':[bbox.tolist(),(bbox+span).tolist()]},files
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',type=Path,required=True);p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with a.job.open('rb') as f:b=f.read(2097153)
        need(len(b)<=2097152,'Job input too large.')
        r,files=run(decode(b))
        if not a.zip:sys.stdout.buffer.write(encode(r));return 0
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
            for k,v in sorted({**files,'report.json':encode(r)}.items()):z.writestr(k,v)
        sys.stdout.buffer.write(b.getvalue());return 0
    except (ValueError,TypeError,OSError,KeyError,np.linalg.LinAlgError) as e:p.exit(2,encode({'error':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
