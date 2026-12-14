"""MossUV: seam-cut LSCM islands, UDIM packing and exact overlap tests."""
import argparse,io,math,sys,zipfile
from collections import defaultdict
from pathlib import Path
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import lsqr
from PIL import Image,ImageDraw
from mossrail_document import decode,encode,sha

def need(x,msg):
    if not x:raise ValueError(msg)
def keys(d,k):return type(d) is dict and d.keys()==set(k)
def n(x,a,b):return type(x) in (int,float) and math.isfinite(x) and a<=x<=b
def integer(x,a,b):return type(x) is int and a<=x<=b
def cross(a,b):return a[0]*b[1]-a[1]*b[0]
def tri_sign(t):return cross(t[1]-t[0],t[2]-t[0])
def cut_charts(f,seams):
    edges=defaultdict(list)
    for i,t in enumerate(f.tolist()):
        for x,y in ((0,1),(1,2),(2,0)):
            edges[tuple(sorted((t[x],t[y])))].append((i,{t[x]:i*3+x,t[y]:i*3+y}))
    need(all(len(a)<=2 for a in edges.values()) and seams<=set(edges),'Nonmanifold input or unknown seam edge.')
    parent=list(range(len(f)*3))
    def get(x):
        while parent[x]!=x:parent[x]=parent[parent[x]];x=parent[x]
        return x
    def merge(a,b):
        a,b=get(a),get(b)
        if a!=b:parent[max(a,b)]=min(a,b)
    adj=defaultdict(set)
    for k,rr in edges.items():
        if k not in seams and len(rr)==2:
            (a,p),(b,q)=rr;adj[a].add(b);adj[b].add(a)
            for v in k:merge(p[v],q[v])
    todo=set(range(len(f))); charts=[]
    while todo:
        s=min(todo);todo.remove(s);sel=[s];queue=[s]
        while queue:
            nxt=adj[queue.pop()]&todo;todo-=nxt;queue.extend(sorted(nxt));sel.extend(nxt)
        ids=sorted(sel);roots=sorted({get(i*3+j) for i in ids for j in range(3)})
        m={q:i for i,q in enumerate(roots)}
        charts.append({'faces':ids,'points':np.array([f[k//3,k%3] for k in roots]),
            'tri':np.array([[m[get(i*3+j)] for j in range(3)] for i in ids],dtype=int)})
    return charts
def localtri(points):
    a,b,c=points;u=b-a;l=np.linalg.norm(u);need(l>1e-10,'Degenerate triangle.')
    v=c-a;x=np.dot(v,u)/l;y=np.linalg.norm(np.cross(u,v))/l
    need(y>1e-10,'Degenerate triangle.')
    return np.array([[0.,0.],[l,0.],[x,y]])
def boundary(f):
    e=defaultdict(int)
    for a,b,c in f.tolist():
        for x,y in ((a,b),(b,c),(c,a)):e[tuple(sorted((x,y)))]+=1
    return sorted({v for k,n in e.items() if n==1 for v in k})
def lscm(v,f):
    bound=boundary(f);need(len(bound)>=2,'Closed chart needs a seam before LSCM.')
    i0=bound[0];i1=max(bound,key=lambda x:np.linalg.norm(v[x]-v[i0]))
    i0=max(bound,key=lambda x:np.linalg.norm(v[x]-v[i1]))
    count=len(v);seq=[];ri=[];ci=[];vals={}
    for fi,t in enumerate(f):
        uv=localtri(v[t]);x,y=uv.T;A=tri_sign(uv);s=math.sqrt(A/2)/A
        gx=np.array([y[1]-y[2],y[2]-y[0],y[0]-y[1]])*s
        gy=np.array([x[2]-x[1],x[0]-x[2],x[1]-x[0]])*s
        for j,k in enumerate(t):
            ri.extend((2*fi,2*fi,2*fi+1,2*fi+1));ci.extend((int(k),int(k)+count,int(k),int(k)+count))
            seq.extend((gx[j],-gy[j],gy[j],gx[j]))
    q=coo_matrix((seq,(ri,ci)),shape=(len(f)*2,count*2)).tocsr()
    fixed=[i0,i1,i0+count,i1+count];start=np.array([0,np.linalg.norm(v[i0]-v[i1]),0,0])
    unlocked=[i for i in range(2*count) if i not in fixed]
    coeff=np.zeros(count*2);coeff[fixed]=start
    if unlocked:
        ls=lsqr(q[:,unlocked],-q[:,fixed]@start,atol=1e-11,btol=1e-11,iter_lim=min(4000,4*count))
        need(ls[1]!=7 and np.isfinite(ls[0]).all(),'LSCM failed to converge.');coeff[unlocked]=ls[0]
    return np.column_stack((coeff[:count],coeff[count:]))
def planar(v,f,kind):
    if kind=='planar-auto':
        p=v[f];norm=np.sum(np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0]),axis=0)
        k=int(np.argmax(abs(norm)))
    else:k='xyz'.index(kind[-1])
    return v[:,[(k+1)%3,(k+2)%3]].copy()
def relax(uv,f,times):
    locked=set(boundary(f));adj=defaultdict(set);accepted=0
    for a,b,c in f.tolist():
        for i,j in ((a,b),(b,c),(c,a)):adj[i].add(j);adj[j].add(i)
    signs=np.array([tri_sign(q) for q in uv[f]])
    for _ in range(times):
        next=uv.copy()
        for i in sorted(set(adj)-locked):
            next[i]=.75*uv[i]+.25*uv[sorted(adj[i])].mean(0)
        if any(tri_sign(q)*s<=1e-14 for q,s in zip(next[f],signs)):break
        uv=next;accepted+=1
    return uv,accepted
def clip_poly(s,t):
    q=list(t)
    if tri_sign(t)<0:q=list(reversed(q))
    p=list(s)
    for a,b in zip(q,q[1:]+q[:1]):
        if not p:return 0
        out=[]
        for u,v in zip(p,p[1:]+p[:1]):
            u0=cross(b-a,u-a);v0=cross(b-a,v-a)
            if (u0>=-1e-10)!=(v0>=-1e-10) and abs(u0-v0)>1e-15:out.append(u+(v-u)*u0/(u0-v0))
            if v0>=-1e-10:out.append(v)
        p=out
    if len(p)<3:return 0
    return abs(sum(cross(a,b) for a,b in zip(p,p[1:]+p[:1])))/2
def overlap(tris,allow):
    lo=tris.min(1);hi=tris.max(1);active=[];tested=0;hits=[]
    for i in sorted(range(len(tris)),key=lambda i:(lo[i,0],i)):
        active=[j for j in active if hi[j,0]>lo[i,0]+1e-9]
        for j in active:
            if hi[j,1]<=lo[i,1]+1e-9 or hi[i,1]<=lo[j,1]+1e-9:continue
            a,b=sorted((int(i),int(j)));tested+=1;need(tested<=200000,'UV overlap candidate limit exhausted.')
            e=clip_poly(tris[a],tris[b])
            if e>1e-8:hits.append({'faces':[a,b],'area':float(e),'authorized':(a,b) in allow})
        active.append(i)
    return hits
def layer(v,f,ch,charts):
    need(keys(ch,('id','method','size','density','padding_px','max_tiles','relax')) and
          type(ch['id']) is str and 1<=len(ch['id'])<=32 and ch['method'] in ('lscm','planar-auto','planar-x','planar-y','planar-z')
          and integer(ch['size'],16,1024) and n(ch['density'],1,512) and integer(ch['padding_px'],1,32)
          and integer(ch['max_tiles'],1,10) and integer(ch['relax'],0,8),'Invalid UV channel.')
    res=ch['size'];pad=ch['padding_px']/res;density=ch['density']
    islands=[]
    for j,chart in enumerate(charts):
        p=v[chart['points']];q=chart['tri']
        u=lscm(p,q) if ch['method']=='lscm' else planar(p,q,ch['method'])
        u,t=relax(u,q,ch['relax']);signs=np.array([tri_sign(x) for x in u[q]])
        need(np.all(abs(signs)>1e-10) and (np.all(signs>0) or np.all(signs<0)),'Folded or degenerate UV island.')
        if signs[0]<0:u[:,1]*=-1
        uv_a=float(np.sum(np.abs(signs))*.5); area=sum(tri_sign(localtri(x))*.5 for x in p[q])
        u=(u-u.min(0))*math.sqrt(area/uv_a)*density/res
        ext=u.max(0);bounds=ext+2*pad
        need(np.max(bounds)<=1,'Island density and padding exceed a single UDIM tile.')
        islands.append((j,chart,u,bounds,t,area))
    shelves=[];out=np.zeros((len(f),3,2));meta=[]
    for i,chart,u,b,t,area in sorted(islands,key=lambda r:(-r[3][1],-r[3][0],r[0])):
        w,h=b;found=None
        for j,s in enumerate(shelves):
            x,y,row_h=s
            if x+w<=1+1e-10 and y+h<=1+1e-10:found=(j,x,y,max(row_h,h));break
            if y+row_h+h<=1+1e-10:found=(j,0,y+row_h,h);break
        if found is None:
            need(len(shelves)<ch['max_tiles'],'UV packing exceeded UDIM budget.')
            found=(len(shelves),0.,0.,h);shelves.append((0.,0.,0.))
        j,x,y,row_h=found;shelves[j]=(x+w,y,row_h)
        packed=u+np.array([j+x+pad,y+pad]);out[chart['faces']]=packed[chart['tri']]
        meta.append({'island':i,'udim':1001+j,'faces':chart['faces'],'relax_passes':t,
                     'world_area':area,'box_xywh':[j+x,y,w,h]})
    per_face=[];areas=0
    for src,tri in zip(v[f],out):
        a=localtri(src);j=(tri[1:]-tri[0]).T@np.linalg.inv((a[1:]-a[0]).T)
        s=np.linalg.svd(j,compute_uv=False)
        need(s[-1]>1e-10,'Packed UV fold or singularity.')
        per_face.append((float(s[0]/s[-1]),math.sqrt(abs(np.linalg.det(j)))*res))
        areas+=abs(tri_sign(tri))*.5
    errs=overlap(out,set())
    need(not any(not r['authorized'] for r in errs),'Packed UVs contain an unauthorized overlap.')
    return {'id':ch['id'],'method':ch['method'],'uv':out.tolist(),'islands':meta,'udim_tiles':len(shelves),
            'occupancy':areas/len(shelves),'texel_density_target':density,
            'texel_density_min':min(x[1] for x in per_face),'texel_density_max':max(x[1] for x in per_face),
            'p95_anisotropy':float(np.percentile([x[0] for x in per_face],95)),'overlaps':errs}
def run(d):
    need(keys(d,('mesh','seams','channels','overlap_audit')) and keys(d['mesh'],('vertices','triangles')),
         'Invalid UV job.')
    raw=d['mesh'];need(type(raw['vertices']) is list and 3<=len(raw['vertices'])<=8192 and
          all(type(v) is list and len(v)==3 and all(n(x,-2000,2000) for x in v) for v in raw['vertices']) and
          type(raw['triangles']) is list and 1<=len(raw['triangles'])<=768 and all(type(f) is list and len(f)==3
          and len(set(f))==3 and all(integer(i,0,len(raw['vertices'])-1) for i in f) for f in raw['triangles']),'Invalid input geometry.')
    v,f=np.array(raw['vertices'],dtype=float),np.array(raw['triangles'],dtype=int)
    for x in v[f]:localtri(x)
    need(type(d['seams']) is list and len(d['seams'])<=384 and all(type(s) is list and len(s)==2 and all(integer(i,0,len(v)-1) for i in s) for s in d['seams'])
         and type(d['channels']) is list and 1<=len(d['channels'])<=4,'Invalid seams or channel count.')
    s={tuple(sorted(x)) for x in d['seams']};charts=cut_charts(f,s);need(len(charts)<=32,'Too many UV islands.')
    out=[layer(v,f,c,charts) for c in d['channels']]
    need(len({r['id'] for r in out})==len(out),'Duplicate UV channel.')
    audit=None
    if d['overlap_audit'] is not None:
        q=d['overlap_audit']
        need(keys(q,('uv','allow')) and type(q['uv']) is list and 2<=len(q['uv'])<=128 and all(type(t) is list and len(t)==3 and
            all(type(p) is list and len(p)==2 and all(n(v,0,10) for v in p) for p in t) for t in q['uv']) and type(q['allow']) is list and
            all(type(p) is list and len(p)==2 and all(integer(x,0,len(q['uv'])-1) for x in p) for p in q['allow']),'Invalid explicit UV overlap audit.')
        audit=overlap(np.array(q['uv'],dtype=float),{tuple(sorted(x)) for x in q['allow']})
    images={}
    for c in out:
        unit=256;im=Image.new('RGB',(unit*c['udim_tiles'],unit),(14,25,39));draw=ImageDraw.Draw(im)
        colors=['#48e0bd','#fac26e','#a6a3f3','#78b3ed']
        for j,row in enumerate(c['islands']):
            for ind in row['faces']:
                xy=[(round(v*unit),round((1-w)*unit)) for v,w in c['uv'][ind]]
                draw.polygon(xy,outline=colors[j%len(colors)],width=1)
        b=io.BytesIO();im.save(b,format='PNG');images['uv-'+c['id']+'.png']=b.getvalue()
    return {'schema':'mossrail.mossuv/v1','seams':len(s),'channels':out,'overlap_audit':audit},images
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',type=Path,required=True);p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with a.job.open('rb') as f:b=f.read(526289)
        need(len(b)<=526288,'UV job exceeds budget.')
        r,files=run(decode(b))
        if not a.zip:sys.stdout.buffer.write(encode(r));return 0
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
            for k,v in sorted({**files,'report.json':encode(r)}.items()):z.writestr(k,v)
        sys.stdout.buffer.write(b.getvalue());return 0
    except (ValueError,OSError,TypeError,KeyError,np.linalg.LinAlgError) as e:p.exit(2,encode({'error':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
