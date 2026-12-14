"""MossSculpt: measured local deformation, sparse undo and mesh refinement."""
import argparse,io,math,resource,subprocess,sys,tempfile,zipfile
from collections import defaultdict
from pathlib import Path
from time import perf_counter_ns
import numpy as np
from scipy.spatial import cKDTree
from mossrail_document import decode,encode,sha

ROOT=Path(__file__).resolve().parents[1]
WORKER=ROOT/'tools/creative-studio/blender/voxel_worker.py'
BRUSHES={'draw','clay','smooth','inflate','crease','grab','flatten','pinch'}
def need(v,msg):
    if not v:raise ValueError(msg)
def shape(v,k):return type(v) is dict and v.keys()==set(k)
def n(v,a,b):return type(v) in (int,float) and math.isfinite(v) and a<=v<=b
def i(v,a,b):return type(v) is int and a<=v<=b
def vec(v,a,b):return type(v) is list and len(v)==3 and all(n(q,a,b) for q in v)
def geometry(d):
    if shape(d,('sphere','lat','lon')):
        need(vec(d['sphere'],.05,10) and i(d['lat'],4,96) and i(d['lon'],8,160),'Invalid diagnostic ellipsoid.')
        L,N=d['lat'],d['lon'];r=np.array(d['sphere']);v=[np.array([0,0,1])*r];f=[]
        for j in range(1,L):
            p=j*math.pi/L
            for k in range(N):
                a=2*k*math.pi/N
                v.append(r*np.array([math.sin(p)*math.cos(a),math.sin(p)*math.sin(a),math.cos(p)]))
        south=len(v);v.append(np.array([0,0,-1])*r)
        for k in range(N):
            nxt=(k+1)%N;f.append((0,1+k,1+nxt))
            for j in range(L-2):
                a=1+j*N+k;b=a+N;c=1+(j+1)*N+nxt;d1=1+j*N+nxt
                f.extend(((a,b,c),(a,c,d1)))
            a=1+(L-2)*N;f.append((a+k,south,a+nxt))
        return np.array(v,dtype=np.float64),np.array(f,dtype=np.int32)
    need(shape(d,('vertices','triangles')) and type(d['vertices']) is list and 4<=len(d['vertices'])<=30000 and
         all(vec(v,-1000,1000) for v in d['vertices']) and type(d['triangles']) is list and 2<=len(d['triangles'])<=45000
         and all(type(f) is list and len(f)==3 and len(set(f))==3 and all(i(k,0,len(d['vertices'])-1) for k in f) for f in d['triangles']),
         'Invalid sculpt triangulation.')
    return np.array(d['vertices'],dtype=np.float64),np.array(d['triangles'],dtype=np.int32)
def topology(v,f):
    t=v[f];area=np.linalg.norm(np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]),axis=1)
    rows=np.concatenate((f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]))
    edge=np.sort(rows,axis=1);_,inv,counts=np.unique(edge,axis=0,return_inverse=True,return_counts=True)
    sign=np.where(rows[:,0]<rows[:,1],1,-1)
    orient=np.bincount(inv,weights=sign)
    return {'triangles':len(f),'vertices':len(v),'boundary_edges':int(np.count_nonzero(counts==1)),
            'orientation_conflicts':int(np.count_nonzero((counts==2)&(orient!=0))),
            'nonmanifold_edges':int(np.count_nonzero(counts>2)),'degenerate_triangles':int(np.count_nonzero(area<1e-12))}
def normals(v,f):
    tri=v[f];fn=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]);out=np.zeros_like(v)
    for k in range(3):np.add.at(out,f[:,k],fn)
    denom=np.linalg.norm(out,axis=1,keepdims=True)
    return np.divide(out,denom,where=denom>1e-10,out=np.zeros_like(out))
def neighbors(f,n):
    g=[set() for _ in range(n)]
    for u,v,w in f:
        g[u].update((v,w));g[v].update((u,w));g[w].update((u,v))
    return [np.array(sorted(s),dtype=np.int32) for s in g]
def multires(v,f,mask):
    out=v.tolist(); newmask=mask.tolist(); edges={}; faces=[]
    def mid(a,b):
        key=tuple(sorted((int(a),int(b))))
        if key not in edges:
            edges[key]=len(out);out.append(((v[a]+v[b])*.5).tolist());newmask.append(bool(mask[a] or mask[b]))
        return edges[key]
    for a,b,c in f:
        x,y,z=mid(a,b),mid(b,c),mid(c,a)
        faces.extend([[a,x,z],[x,b,y],[z,y,c],[x,y,z]])
    need(len(out)<=40000 and len(faces)<=80000,'Subdivision exceeds dense mesh budget.')
    return np.array(out),np.array(faces,dtype=np.int32),np.array(newmask)
def dynamic(v,f,mask,hits,max_splits):
    faces_by=defaultdict(list)
    for fi,(a,b,c) in enumerate(f):
        for edge in ((a,b),(b,c),(c,a)):
            faces_by[tuple(sorted(map(int,edge)))].append(fi)
    active=set(hits);chosen={};locked_faces=set()
    possible=sorted(((float(np.linalg.norm(v[a]-v[b])),a,b) for a,b in faces_by if a in active and b in active and not mask[a] and not mask[b]),reverse=True)
    for _,u,t in possible:
        touch=faces_by[(u,t)]
        if any(x in locked_faces for x in touch):continue
        chosen[(u,t)]=len(v)+len(chosen);locked_faces.update(touch)
        if len(chosen)>=max_splits:break
    out=v.tolist()+[((v[a]+v[b])*.5).tolist() for a,b in chosen]
    f2=[]
    for face in f:
        a,b,c=map(int,face);hit=None
        for x,y,z in ((a,b,c),(b,c,a),(c,a,b)):
            mid=chosen.get(tuple(sorted((x,y))))
            if mid is not None:hit=(x,y,z,mid);break
        if hit:
            x,y,z,mid=hit;f2.extend([[x,mid,z],[mid,y,z]])
        else:f2.append([a,b,c])
    return np.array(out),np.array(f2,dtype=np.int32),len(chosen)
def validated(stroke):
    need(shape(stroke,('mode','center','normal','drag','radius','strength','symmetry')) and stroke['mode'] in BRUSHES
         and vec(stroke['center'],-1000,1000) and vec(stroke['normal'],-1,1) and vec(stroke['drag'],-2,2)
         and n(stroke['radius'],.005,10) and n(stroke['strength'],-.5,.5)
         and stroke['symmetry'] in ('none','x','y','z') and np.linalg.norm(stroke['normal'])>1e-6,'Invalid sculpt brush.')
def dab(v,f,mask,g,d):
    validated(d);center=np.array(d['center'],dtype=float);normal=np.array(d['normal'],dtype=float);normal/=np.linalg.norm(normal)
    drag=np.array(d['drag']);sym=d['symmetry'];r=d['radius'];s=d['strength']
    tree_start=perf_counter_ns();tree=cKDTree(v,leafsize=16);tree_ns=perf_counter_ns()-tree_start
    mirrors=[(center,normal,drag)]
    if sym!='none':
        j='xyz'.index(sym);flip=np.ones(3);flip[j]=-1
        mirrors.append((center*flip,normal*flip,drag*flip))
    delta=np.zeros_like(v);hits=set();mode=d['mode']
    if mode in ('inflate','crease'):norm=normals(v,f)
    for c,N,dr in mirrors:
        targets=np.array(sorted(i for i in tree.query_ball_point(c,r) if not mask[i]),dtype=np.int32)
        if not len(targets):continue
        hits.update(targets.tolist());p=v[targets];rel=p-c
        z=np.linalg.norm(rel,axis=1)/r; fall=(1-z*z)**2
        H=(rel@N)[:,None];tangent=rel-H*N
        if mode=='grab':q=np.tile(dr,(len(p),1))*s
        elif mode=='draw':q=np.tile(N,(len(p),1))*s
        elif mode=='clay':q=np.maximum(0,abs(s)*.6-H)*N*math.copysign(1,s)
        elif mode=='flatten':q=-H*N*abs(s)
        elif mode=='pinch':q=-tangent*s
        elif mode=='inflate':q=norm[targets]*s
        elif mode=='crease':q=(-tangent*.5-norm[targets]*.45)*s
        else:
            averages=np.array([v[g[j]].mean(axis=0) if len(g[j]) else v[j] for j in targets])
            q=(averages-p)*abs(s)
        step=q*fall[:,None]
        better=np.linalg.norm(step,axis=1)>np.linalg.norm(delta[targets],axis=1)
        delta[targets[better]]=step[better]
    ids=np.array(sorted(hits),dtype=np.int32);before=v[ids].copy()
    v[ids]+=delta[ids]
    return ids,before,tree_ns
def voxel(v,f,step,mask):
    need(not np.any(mask),'Voxel remesh replaces topology; export an explicitly unmasked copy first.')
    with tempfile.TemporaryDirectory(prefix='moss-voxel-') as tmp:
        root=Path(tmp);job=root/'in.json';out=root/'out.json'
        job.write_bytes(encode({'vertices':v.tolist(),'triangles':f.tolist(),'voxel_size':step}))
        p=subprocess.run(['/usr/bin/prlimit','--as=4294967296','--cpu=25','--core=0','--','/usr/bin/blender','--background',
                          '--factory-startup','--disable-autoexec','--threads','1','--python-exit-code','70',
                          '--python',str(WORKER),'--',str(job),str(out)],cwd=root,stdin=subprocess.DEVNULL,capture_output=True,
                         timeout=25,env={'PATH':'/usr/bin:/bin','HOME':'/nonexistent','LC_ALL':'C.UTF-8','OMP_NUM_THREADS':'1'})
        need(p.returncode==0 and out.is_file(),(p.stdout+p.stderr).decode(errors='replace')[-600:])
        need(out.stat().st_size<16*1024*1024,'Voxel output too large.')
        data=decode(out.read_bytes())
        vv,ff=geometry(data)
    return data,topology(vv,ff)
def run(d):
    need(shape(d,('mesh','mask_below_z','multires','strokes','dynamic_splits','voxel_copy')) and n(d['mask_below_z'],-1000,1000)
         and i(d['multires'],0,1) and type(d['strokes']) is list and 1<=len(d['strokes'])<=32 and
         i(d['dynamic_splits'],0,128) and (d['voxel_copy'] is None or n(d['voxel_copy'],.02,1)),'Invalid sculpt plan.')
    v,f=geometry(d['mesh']);start=topology(v,f);mask=v[:,2]<d['mask_below_z']
    if d['multires']:v,f,mask=multires(v,f,mask)
    frozen=v[mask].copy();original=v.tobytes();g=neighbors(f,len(v));history=[];rows=[];all_hits=set();lat=[]
    for s in d['strokes']:
        before=perf_counter_ns();ids,old,t=dab(v,f,mask,g,s)
        took=perf_counter_ns()-before;history.append((ids,old,v[ids].copy()));all_hits.update(ids.tolist());lat.append(took)
        rows.append({'mode':s['mode'],'changed_vertices':int(np.count_nonzero(np.any(old!=v[ids],axis=1))),
                     'elapsed_ns':took,'spatial_build_ns':t})
    final=sculpt_sha=sha(v.tobytes())
    for ids,old,_ in reversed(history):v[ids]=old
    need(v.tobytes()==original,'Local undo failed to recover baseline.')
    for ids,_,new in history:v[ids]=new
    need(sha(v.tobytes())==final,'Local redo changed the result.')
    need(np.array_equal(v[mask],frozen),'Masked vertices changed.')
    patches=sum(i.nbytes+a.nbytes+b.nbytes for i,a,b in history)
    v2,f2,nverts=dynamic(v,f,mask,all_hits,d['dynamic_splits']) if d['dynamic_splits'] else (v,f,0)
    need(np.array_equal(v2[:len(v)][mask],frozen),'Topology refinement moved protected vertices.')
    end=topology(v2,f2)
    need(not any(end[k] for k in ('orientation_conflicts','nonmanifold_edges','degenerate_triangles'))
         and end['boundary_edges']==start['boundary_edges'],'Sculpt damaged topology.')
    mesh={'vertices':v2.tolist(),'triangles':f2.tolist()}
    files={'sculpt-mesh.json':encode(mesh)}
    voxel_stats=None
    if d['voxel_copy'] is not None:
        vox,voxel_stats=voxel(v2,f2,d['voxel_copy'],np.zeros(len(v2),dtype=bool))
        need(not any(voxel_stats[k] for k in ('nonmanifold_edges','orientation_conflicts','degenerate_triangles','boundary_edges')),
             'Voxel remesh did not produce a clean closed copy.')
        files['voxel-copy.json']=encode(vox)
    lat.sort()
    return {'schema':'mossrail.mosssculpt/v1','initial':start,'final':end,'strokes':rows,'protected_vertices':int(mask.sum()),
            'masked_positions_exact':True,'local_undo_redo_exact':True,'sculpt_sha256':sculpt_sha,'dynamic_splits':nverts,
            'voxel_unmasked_copy':voxel_stats,'p95_stroke_ns':lat[(len(lat)*95+99)//100-1],
            'delta_storage_bytes':patches,'mesh_arrays_bytes':v2.nbytes+f2.nbytes,'peak_process_rss_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024},files
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',type=Path,required=True);p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with a.job.open('rb') as f:b=f.read(4*1024*1024+1)
        need(len(b)<=4*1024*1024,'Sculpt job exceeds byte budget.')
        r,fs=run(decode(b))
        if not a.zip:sys.stdout.buffer.write(encode(r));return 0
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
            for k,v in sorted({**fs,'report.json':encode(r)}.items()):z.writestr(k,v)
        sys.stdout.buffer.write(b.getvalue());return 0
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as e:p.exit(2,encode({'error':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
