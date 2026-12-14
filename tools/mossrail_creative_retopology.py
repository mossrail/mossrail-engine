"""MossRetopo: guided edge-constrained quadrics and projected mesh diagnostics."""
import argparse,io,math,sys,zipfile
from collections import defaultdict
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from scipy.spatial import cKDTree
from mossrail_document import decode,encode,sha
from mossrail_creative_sculpt import geometry,topology,dynamic,neighbors

def need(v,msg):
    if not v:raise ValueError(msg)
def shape(v,k):return type(v) is dict and v.keys()==set(k)
def num(v,a,b):return type(v) in (float,int) and math.isfinite(v) and a<=v<=b
def edges(f):
    e=defaultdict(list);vf=defaultdict(set);vs=defaultdict(set)
    for j,(a,b,c) in enumerate(f.tolist()):
        for x,y in ((a,b),(b,c),(c,a)):
            e[tuple(sorted((x,y)))].append(j);vs[x].add(y);vs[y].add(x);vf[x].add(j)
    return e,vf,vs
def qem(v,f,attrs,locked,target,max_ops):
    vs=v.copy();fs=f.copy();av=attrs.copy()
    xx=vs[fs];nn=np.cross(xx[:,1]-xx[:,0],xx[:,2]-xx[:,0]);sizes=np.linalg.norm(nn,axis=1)
    need(np.min(sizes)>1e-9,'Input mesh contains degenerate faces.')
    nn/=sizes[:,None];planes=np.column_stack((nn,-np.sum(nn*xx[:,0],axis=1)))
    qp=planes[:,:,None]*planes[:,None,:]*sizes[:,None,None]
    Q=np.zeros((len(v),4,4))
    for j in range(3):np.add.at(Q,fs[:,j],qp)
    steps=0;costs=[]
    while len(fs)>target and steps<max_ops:
        e,vf,adj=edges(fs)
        picks=np.array([edge for edge in sorted(e) if not locked[edge[0]] and not locked[edge[1]]
                        and len(e[edge])==2 and len(adj[edge[0]]&adj[edge[1]])==2],dtype=np.int32)
        if not picks.size:break
        u,w=picks.T
        A=np.column_stack((vs[u],np.ones(len(u))));diff=np.column_stack((vs[w]-vs[u],np.zeros(len(u))))
        q=Q[u]+Q[w]; den=np.einsum('ij,ijk,ik->i',diff,q,diff); lin=np.einsum('ij,ijk,ik->i',diff,q,A)
        t=np.clip(np.divide(-lin,den,out=np.full(len(u),.5),where=den>1e-12),0,1)
        loc=A+t[:,None]*diff; cost=np.einsum('ij,ijk,ik->i',loc,q,loc)
        selected=None
        for idx in np.argsort(cost,kind='stable'):
            a,b=map(int,picks[idx]);ids=sorted((vf[a]|vf[b])-set(e[(a,b)]))
            s0=vs[fs[ids]];s1=s0.copy();mask=(fs[ids]==a)|(fs[ids]==b);s1[mask]=loc[idx,:3]
            p0=np.cross(s0[:,1]-s0[:,0],s0[:,2]-s0[:,0]);p1=np.cross(s1[:,1]-s1[:,0],s1[:,2]-s1[:,0])
            if np.any(np.linalg.norm(p1,axis=1)<1e-9) or np.any(np.sum(p0*p1,axis=1)<=1e-12):continue
            selected=idx;break
        if selected is None:break
        j=selected; a,b=map(int,picks[j]);vs[a]=loc[j,:3];av[a]=av[a]*(1-t[j])+av[b]*t[j];Q[a]+=Q[b]
        fs[fs==b]=a;fs=fs[(fs[:,0]!=fs[:,1])&(fs[:,0]!=fs[:,2])&(fs[:,1]!=fs[:,2])]
        steps+=1;costs.append(float(cost[j]))
    live=np.unique(fs);lut=np.full(len(v),-1,dtype=np.int32);lut[live]=np.arange(len(live))
    need(np.all(lut[locked]>=0) and np.array_equal(v[locked],vs[locked]) and np.array_equal(attrs[locked],av[locked]),
         'A preserved guide or border attribute was changed.')
    return vs[live],lut[fs],av[live],lut,{'collapses':steps,'max_quadric_cost':max(costs,default=0.)}
class Projection:
    def __init__(self,v,f):
        self.tri=v[f];self.f=f;self.tree=cKDTree(np.mean(self.tri,axis=1))
    def locate(self,points):
        k=min(24,len(self.tri));_,idx=self.tree.query(points,k=k)
        if k==1:idx=idx[:,None]
        tri=self.tri[idx]
        p=points[:,None,:];a,b,c=np.moveaxis(tri,-2,0)
        u=b-a;v=c-a;d=p-a
        du=np.sum(d*u,axis=-1);dv=np.sum(d*v,axis=-1)
        uu=np.sum(u*u,axis=-1);uv=np.sum(u*v,axis=-1);vv=np.sum(v*v,axis=-1)
        div=uu*vv-uv*uv
        s=(vv*du-uv*dv)/np.maximum(1e-18,div); t=(uu*dv-uv*du)/np.maximum(1e-18,div)
        bary=np.stack((1-s-t,s,t),axis=-1)
        point=a+s[:,:,None]*u+t[:,:,None]*v
        dist=np.sum((p-point)**2,axis=-1)
        dist=np.where(np.min(bary,axis=2)>=-1e-10,dist,np.inf)
        for l,j in ((0,1),(1,2),(2,0)):
            aa,bb=tri[:,:,l],tri[:,:,j];ab=bb-aa
            r=np.clip(np.sum((p-aa)*ab,axis=-1)/np.maximum(1e-18,np.sum(ab*ab,axis=-1)),0,1)
            q=aa+r[:,:,None]*ab;ds=np.sum((q-p)**2,axis=-1);sel=ds<dist
            bc=np.zeros_like(bary);bc[:,:,l]=1-r;bc[:,:,j]=r
            bary=np.where(sel[:,:,None],bc,bary);point=np.where(sel[:,:,None],q,point);dist=np.where(sel,ds,dist)
        ix=np.argmin(dist,axis=1);n=np.arange(len(points))
        return point[n,ix],idx[n,ix],bary[n,ix],np.sqrt(dist[n,ix])
def silhouette(v,f,lo,hi,drop):
    xy=[i for i in range(3) if i!=drop];norm=(v[:,xy]-lo[xy])/(hi[xy]-lo[xy]+1e-9)
    points=norm*116+6
    im=Image.new('1',(128,128));draw=ImageDraw.Draw(im)
    for face in f:draw.polygon([tuple(points[j]) for j in face],fill=1)
    return np.asarray(im,dtype=bool)
def quality(v,f):
    t=v[f];lengths=sum(np.sum((t[:,i]-t[:,(i+1)%3])**2,axis=1) for i in range(3))
    area=np.linalg.norm(np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]),axis=1)*.5
    return float(np.percentile(4*np.sqrt(3)*area/lengths,10))
def posed(v,weights,angle):
    a=math.radians(angle);r=np.array([[1,0,0],[0,math.cos(a),-math.sin(a)],[0,math.sin(a),math.cos(a)]])
    return weights[:,None]*(v@r.T)+(1-weights[:,None])*v
def export(v,f,a):
    return {'vertices':v.tolist(),'triangles':f.tolist(),'uv':a[:,:2].tolist(),
            'skin_weights':np.column_stack((1-a[:,2],a[:,2])).tolist()}
def run(d):
    need(shape(d,('mesh','targets','guide','remesh_splits','pose_deg')) and type(d['targets']) is list and
         1<=len(d['targets'])<=4 and all(num(t,.12,.95) for t in d['targets'])
         and type(d['remesh_splits']) is int and 1<=d['remesh_splits']<=64 and num(d['pose_deg'],-75,75),
         'Invalid retopology recipe.')
    v,f=geometry(d['mesh']);need(len(f)<=2400,'Use a bounded local retopology region.')
    guard=np.zeros(len(v),dtype=bool)
    need(type(d['guide']) is list and 3<=len(d['guide'])<=32 and len(set(d['guide']))==len(d['guide']) and
         all(type(i) is int and 0<=i<len(v) for i in d['guide']),'Bad retopology guide loop.')
    e,_,_=edges(f)
    for a,b in zip(d['guide'],d['guide'][1:]+d['guide'][:1]):
        need(tuple(sorted((a,b))) in e,'Guide must follow existing edges.')
    guard[d['guide']]=True
    for (a,b),incident in e.items():
        if len(incident)!=2:guard[[a,b]]=True
    lo=v.min(0);hi=v.max(0);a=(v-lo)/np.maximum(1e-9,hi-lo)
    if d['mesh'].get('lat'):
        # Longitude seam and first/last rings are kept pinned.
        L=d['mesh']['lat'];N=d['mesh']['lon'];guard[np.arange(1,1+(L-1)*N,N)]=True
    ref=Projection(v,f); base=[silhouette(v,f,lo,hi,i) for i in range(3)]
    before=topology(v,f);files={};rows=[]
    for i,t in enumerate(d['targets']):
        w,g,b,lookup,receipt=qem(v,f,a,guard,max(4,round(len(f)*t)),560)
        check=topology(w,g);need(check['boundary_edges']==before['boundary_edges'] and
          not any(check[k] for k in ('nonmanifold_edges','orientation_conflicts','degenerate_triangles')),'LOD violated mesh topology.')
        ds=ref.locate(w)[3]; inv=Projection(w,g).locate(v)[3]
        point,pr,weights,e=ref.locate(w)
        target=posed(v,a[:,2],d['pose_deg'])
        predicted=np.sum(target[f[pr]]*weights[:,:,None],axis=1)
        # Isolate deformation error by comparing displacements, not bind-pose offsets.
        err=np.linalg.norm((posed(w,b[:,2],d['pose_deg'])-w)-(predicted-point),axis=1)
        iou=[]
        for j,p in enumerate(base):
            q=silhouette(w,g,lo,hi,j);iou.append(float(np.count_nonzero(p&q)/max(1,np.count_nonzero(p|q))))
        gl=[int(lookup[x]) for x in d['guide']]
        ed=edges(g)[0];need(all(tuple(sorted((u,vv))) in ed for u,vv in zip(gl,gl[1:]+gl[:1])),'Guide edge loop did not survive.')
        rows.append({**receipt,**check,'target_ratio':t,'guide_vertices':gl,
                     'sampled_projection_max':float(max(ds.max(),inv.max())),'silhouette_iou':iou,
                     'triangle_quality_p10':quality(w,g),'pose_displacement_error_p95':float(np.percentile(err,95))})
        files[f'lod-{i+1}.json']=encode(export(w,g,b))
    # Split longest non-guide edges, then lightly relax vertices on the
    # tangent plane and reproject both positions and attributes to source.
    w,g,new=dynamic(v,f,guard,range(len(v)),d['remesh_splits']);locks=np.zeros(len(w),dtype=bool);locks[:len(v)]=guard
    adj=neighbors(g,len(w));nn=np.zeros_like(w);tri=w[g];norm=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    for j in range(3):np.add.at(nn,g[:,j],norm)
    nn/=np.maximum(1e-12,np.linalg.norm(nn,axis=1,keepdims=True))
    relax=np.array([w[k].mean(0)-w[i] if len(k) else np.zeros(3) for i,k in enumerate(adj)])
    tang=relax-np.sum(relax*nn,axis=1,keepdims=True)*nn;prop=w.copy();prop[~locks]+=.12*tang[~locks]
    pos,faces,bc,error=ref.locate(prop);pos[locks]=w[locks]
    attr=np.sum(a[f[faces]]*bc[:,:,None],axis=1);attr[:len(v)][guard]=a[guard]
    need(np.array_equal(pos[:len(v)][guard],v[guard]),'Remesh moved guide.')
    out=topology(pos,g);need(not any(out[k] for k in ('nonmanifold_edges','orientation_conflicts','degenerate_triangles')),'Remesh invalid.')
    files['projected-remesh.json']=encode(export(pos,g,attr))
    return {'schema':'mossrail.creative-retopo/v1','source':before,'locked_border_seam_guide_vertices':int(guard.sum()),
            'lods':rows,'remesh':{**out,'splits':new,'max_projection_correction':float(error.max()),'quality_p10':quality(pos,g)},
            'scope':'Edge-constrained QEM; sampled nearest triangle projection on 24 centroid candidates. Not a global Hausdorff guarantee.'},files
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',type=Path,required=True);p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with a.job.open('rb') as f:b=f.read(1048577)
        need(len(b)<=1048576,'Geometry recipe too large.')
        r,data=run(decode(b))
        if not a.zip:sys.stdout.buffer.write(encode(r));return 0
        out=io.BytesIO()
        with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
            for k,v in sorted({**data,'report.json':encode(r)}.items()):z.writestr(k,v)
        sys.stdout.buffer.write(out.getvalue());return 0
    except (ValueError,KeyError,TypeError,OSError) as e:p.exit(2,encode({'error':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
