"""Robust geometry checks, BVH intersection candidates, CSG and repair."""
import argparse,io,os,re,subprocess,sys,tempfile,zipfile
from decimal import Decimal,localcontext
from pathlib import Path
from mossrail_document import decode,encode,sha
from mossrail_creative_mesh import topology
from mossrail_studio_rig_intersection import _normal,_classify

ROOT=Path(__file__).resolve().parents[1]
WORKER=ROOT/'tools/creative-studio/blender/boolean_worker.py'
def need(v,m):
    if not v:raise ValueError(m)
def num(x,a,b):return type(x) in (int,float) and a<=x<=b
def ints(x,a,b):return type(x) is int and a<=x<=b
def shape(x,k):return type(x) is dict and x.keys()==set(k)
def isvec(v):return type(v) is list and len(v)==3 and all(num(i,-10000,10000) for i in v)
def det(a,b,c):
    return a[0]*(b[1]*c[2]-b[2]*c[1])-a[1]*(b[0]*c[2]-b[2]*c[0])+a[2]*(b[0]*c[1]-b[1]*c[0])
def orient(a,b,c,d,epsilon):
    # Filter quick signs, recompute near coplanarity at high precision.
    def diff(t,q):return tuple(i-j for i,j in zip(t,q))
    v=[diff(x,d) for x in (a,b,c)];fast=det(*v);scale=max(1,max(abs(q) for x in v for q in x))**3
    fallback=abs(fast)<=max(epsilon,1e-13)*scale
    if fallback:
        with localcontext() as ctx:
            ctx.prec=96
            rows=[tuple(Decimal.from_float(float(i)) for i in x) for x in (a,b,c,d)]
            exact=det(*(diff(p,rows[-1]) for p in rows[:-1]))
            sign=(exact>0)-(exact<0)
            actual=float(exact)
    else:sign=(fast>0)-(fast<0);actual=fast
    return {'sign':sign,'determinant':actual,'high_precision_used':fallback,'near_within_tolerance':abs(actual)<=epsilon*scale}
def leaf_bounds(pts):
    return tuple((min(p),max(p)) for p in zip(*pts))
def union_many(ls):
    return tuple((min(x[i][0] for x in ls),max(x[i][1] for x in ls)) for i in range(3))
def bvh(ids,boxes):
    bound=union_many([boxes[i] for i in ids])
    if len(ids)<=4:return (bound,ids,None,None)
    k=max(range(3),key=lambda j:bound[j][1]-bound[j][0])
    ordered=sorted(ids,key=lambda j:((boxes[j][k][1]+boxes[j][k][0])*.5,j));m=len(ordered)//2
    return (bound,None,bvh(ordered[:m],boxes),bvh(ordered[m:],boxes))
def intersections(d,e):
    need(shape(d,('vertices','triangles')) and type(d['vertices']) is list and 3<=len(d['vertices'])<=4096 and
         all(isvec(v) for v in d['vertices']) and type(d['triangles']) is list and 1<=len(d['triangles'])<=2048,'Bad triangle query.')
    tris=d['triangles'];v=d['vertices'];pts=[];N=[];invalid=[]
    for i,f in enumerate(tris):
        need(type(f) is list and len(f)==3 and all(ints(j,0,len(v)-1) for j in f),'Unknown triangle vertex.')
        p=tuple(v[j] for j in f);pts.append(p);n=_normal(p,e);N.append(n)
        if n is None:invalid.append(i)
    boxes=[leaf_bounds(p) for p in pts];root=bvh(list(range(len(tris))),boxes)
    hits={'crossing':[],'coplanar_overlap':[],'contact':[]}; tested=0
    def broad(a,b):return all(u[1]+e>=v[0] and v[1]+e>=u[0] for u,v in zip(a,b))
    def query(node,j):
        nonlocal tested
        box,ids,l,r=node
        if not broad(box,boxes[j]):return
        if ids is None:query(l,j);query(r,j);return
        for k in ids:
            if k<=j or N[k] is None or len(set(tris[k])&set(tris[j]))>=1 or not broad(boxes[k],boxes[j]):continue
            tested+=1;need(tested<=160000,'Intersection candidate budget exceeded.')
            kind=_classify(pts[k],N[k],pts[j],N[j],e)
            if kind and len(hits[kind])<2048:hits[kind].append([j,k])
    for i,n in enumerate(N):
        if n is not None:query(root,i)
    return {'tested_nonadjacent_pairs':tested,'total_possible_pairs':len(tris)*(len(tris)-1)//2,
            'degenerate_faces':invalid,'face_witnesses':hits}
def signed_volume(mesh):
    vs=mesh['vertices'];res=0.0
    for f in mesh['faces']:
        a,*w=f['verts']
        for b,c in zip(w,w[1:]):res+=det(vs[a],vs[b],vs[c])/6
    return res
def clean(t,closed):
    return not any(t[x] for x in ('nonmanifold_edges','disconnected_vertex_fans','orientation_conflicts',
                                   'degenerate_faces','collapsed_uv_faces')) and (not closed or not t['boundary_edges'])
def run(d):
    need(shape(d,('tolerance','predicates','intersection','cases')) and num(d['tolerance'],1e-12,1e-3),'Bad geometry recipe.')
    e=d['tolerance'];pres=d['predicates']
    need(type(pres) is list and 1<=len(pres)<=64 and all(type(p) is list and len(p)==4 and all(isvec(v) for v in p) for p in pres),
         'Invalid orientation probes.')
    orientations=[orient(*row,e) for row in pres];cross=intersections(d['intersection'],e)
    cases=d['cases'];need(type(cases) is list and 1<=len(cases)<=16,'Bad solid operation list.')
    valid=[];refused={};seen=set()
    for c in cases:
        need(shape(c,('id','op','a','b','repair')) and type(c['id']) is str and re.fullmatch('[a-z][a-z0-9-]{0,35}',c['id'])
             and c['id'] not in seen and c['op'] in ('union','intersection','difference','repair'),'Invalid CSG case.')
        seen.add(c['id'])
        a=topology(c['a'])
        if c['op']=='repair':
            x=c['repair'];need(c['b'] is None and shape(x,('weld','hole_sides')) and num(x['weld'],1e-7,.03)
                              and ints(x['hole_sides'],0,24),'Invalid weld or hole limits.')
        else:
            b=topology(c['b']);need(c['repair'] is None,'Boolean inputs do not implicitly apply repair.')
            if not clean(a,True) or not clean(b,True) or signed_volume(c['a'])<=e or signed_volume(c['b'])<=e:
                refused[c['id']]={'reason':'invalid closed, positive-volume operand','a':a,'b':b}
                continue
        valid.append(c)
    need(valid,'No valid geometry cases to run.')
    with tempfile.TemporaryDirectory(prefix='moss-geometry-') as td:
        w=Path(td);d0=w/'args.json';out=w/'reply.json';d0.write_bytes(encode(valid))
        p=subprocess.run(['/usr/bin/prlimit','--as=4294967296','--cpu=24','--core=0','--','/usr/bin/blender','--background',
                          '--factory-startup','--disable-autoexec','--threads','1','--python-exit-code','70',
                          '--python',str(WORKER),'--',str(d0),str(out)],cwd=w,stdin=subprocess.DEVNULL,capture_output=True,timeout=30,
                         env={'PATH':'/usr/bin:/bin','LC_ALL':'C.UTF-8','HOME':'/nonexistent','OMP_NUM_THREADS':'1'})
        need(p.returncode==0 and out.is_file(),(p.stderr+p.stdout).decode(errors='replace')[-600:])
        need(out.stat().st_size<=16*1024*1024,'Geometry worker response too large.')
        res=decode(out.read_bytes())
    result={};files={}
    for c in valid:
        x=res[c['id']];m=x.pop('mesh')
        if m is None:result[c['id']]={**x,'volume':0};continue
        t=topology(m);need(clean(t,True),'Result is not a valid oriented manifold with UVs.')
        b=encode(m);files[c['id']+'.mesh.json']=b
        result[c['id']]={**x,'volume':signed_volume(m),'topology':t,'sha256':sha(b)}
    return {'schema':'mossrail.creative-csg/v1','solver':'Blender Boolean EXACT headless',
            'numeric_tolerance':e,'orientation_probes':orientations,'bvh':cross,
            'results':result,'refused':refused,'scope':'Triangle BVH reports nonadjacent surface intersections, not solid containment.'},files
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',type=Path,required=True)
    p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with a.job.open('rb') as f:b=f.read(2097153)
        need(len(b)<=2097152,'Input geometry exceeds limits.')
        r,fs=run(decode(b))
        if not a.zip:sys.stdout.buffer.write(encode(r));return 0
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
            for n,v in sorted({**fs,'report.json':encode(r)}.items()):z.writestr(n,v)
        sys.stdout.buffer.write(b.getvalue());return 0
    except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError) as e:p.exit(2,encode({'error':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
