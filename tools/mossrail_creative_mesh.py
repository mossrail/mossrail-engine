"""MossMesh: bounded mesh edits with independent half-edge and UV receipts."""
import argparse,io,math,os,sys,subprocess,tempfile,zipfile
from collections import defaultdict
from pathlib import Path
from mossrail_document import decode,encode,sha
from mossrail_studio_geometry import gltf

ROOT=Path(__file__).resolve().parents[1]
WORKER=ROOT/'tools/creative-studio/blender/mesh_worker.py'
RECORDS={'snap':('verts','step'),'inset':('faces','distance'),'extrude':('face','distance'),
         'bevel':('edges','distance','segments'),'bridge':('edges',),'merge':('verts','tolerance'),
         'dissolve':('edges',),'knife':('face','anchors'),'loop-cut':('edge',),'triangulate':(),
         'catmull-clark':('levels',)}
def need(v,msg):
    if not v:raise ValueError(msg)
def shape(x,k):return type(x) is dict and x.keys()==set(k)
def n(x,a,b):return type(x) in (int,float) and math.isfinite(x) and a<=x<=b
def integer(x,a,b):return type(x) is int and a<=x<=b
def vec(a,k,x,y):return type(a) is list and len(a)==k and all(n(v,x,y) for v in a)
def area2(f):
    return sum(a*d-b*c for (a,b),(c,d) in zip(f,f[1:]+f[:1]))*.5
def topology(doc):
    need(shape(doc,('vertices','faces')) and type(doc['vertices']) is list and 3<=len(doc['vertices'])<=4096
         and all(vec(p,3,-10000,10000) for p in doc['vertices']) and type(doc['faces']) is list
         and 1<=len(doc['faces'])<=8192,'Invalid indexed mesh.')
    vs=doc['vertices'];edges=defaultdict(list);deg=bad_uv=0;used=set()
    for i,f in enumerate(doc['faces']):
        need(shape(f,('verts','uv','material')) and integer(f['material'],0,31) and type(f['verts']) is list
             and 3<=len(f['verts'])<=32 and len(f['verts'])==len(set(f['verts'])) and
             all(integer(v,0,len(vs)-1) for v in f['verts']) and type(f['uv']) is list and
             len(f['uv'])==len(f['verts']) and all(vec(p,2,-64,64) for p in f['uv']),'Invalid face winding or UV corners.')
        idx=f['verts'];used.update(idx);xyz=[vs[x] for x in idx]
        ax=math.sqrt(sum(area2([(p[j],p[(j+1)%3]) for p in xyz])**2 for j in range(3)))
        deg+=ax<1e-9;bad_uv+=abs(area2(f['uv']))<1e-10
        for a,b in zip(idx,idx[1:]+idx[:1]):
            edges[tuple(sorted((a,b)))].append((i,a,b))
    flip=sum(len(es)==2 and es[0][1:]==es[1][1:] for es in edges.values())
    fan=sum(len(e)>2 for e in edges.values());border=sum(len(e)==1 for e in edges.values())
    face_indices=defaultdict(set)
    for i,f in enumerate(doc['faces']):
        for v in f['verts']:face_indices[v].add(i)
    adj=defaultdict(lambda:defaultdict(set))
    for (u,v),rows in edges.items():
        if len(rows)==2:
            a,b=(r[0] for r in rows)
            for k in (u,v):adj[k][a].add(b);adj[k][b].add(a)
    vertex_fans=0
    for vertex,faces in face_indices.items():
        seen={next(iter(faces))};queue=list(seen)
        while queue:
            for f in adj[vertex][queue.pop()]-seen:seen.add(f);queue.append(f)
        vertex_fans+=seen!=faces
    return {'vertices':len(vs),'used_vertices':len(used),'edges':len(edges),'faces':len(doc['faces']),
            'boundary_edges':border,'nonmanifold_edges':fan,'disconnected_vertex_fans':vertex_fans,
            'orientation_conflicts':flip,'degenerate_faces':deg,'collapsed_uv_faces':bad_uv,
            'uv_corners':sum(len(f['uv']) for f in doc['faces']),'euler':len(used)-len(edges)+len(doc['faces'])}
def edit_contract(x):
    need(type(x) is dict and x.get('op') in RECORDS and shape(x,('op',*RECORDS[x['op']])),
         'Unknown operation or untrusted worker options.')
    for k,v in x.items():
        if k=='op':continue
        elif k in ('steps','step','distance','tolerance'):
            need(n(v,.00001,8) or k=='distance' and n(v,-8,-.00001),'Invalid geometric edit tolerance.')
        elif k in ('face','levels','segments'):
            need(integer(v,0,4095) if k=='face' else integer(v,1,2 if k=='levels' else 5),'Invalid edit integer.')
        elif k in ('verts','faces','anchors'):
            need(type(v) is list and 1<=len(v)<=64 and all(integer(i,0,8191) for i in v) and len(set(v))==len(v)
                 and (k!='anchors' or len(v)==2) and (x['op']!='merge' or len(v)>=2),'Bad mesh selection.')
        elif k in ('edges','edge'):
            vv=[v] if k=='edge' else v
            need(type(vv) is list and 1<=len(vv)<=128 and all(type(q) is list and len(q)==2 and
                 all(integer(i,0,4095) for i in q) and q[0]!=q[1] for q in vv),'Bad edge selection.')
def worker(cases,exe='/usr/bin/blender'):
    with tempfile.TemporaryDirectory(prefix='mossmesh-native-') as tmp:
        w=Path(tmp);args=w/'job.json';out=w/'result.json'
        args.write_bytes(encode(cases))
        q=subprocess.run(['/usr/bin/prlimit','--as=4294967296','--cpu=22','--core=0','--',exe,'--background',
                          '--factory-startup','--disable-autoexec','--threads','1','--python-exit-code','70',
                          '--python',str(WORKER),'--',str(args),str(out)],cwd=w,stdin=subprocess.DEVNULL,
                         capture_output=True,timeout=28,env={'PATH':'/usr/bin:/bin','LC_ALL':'C.UTF-8','HOME':'/nonexistent','OMP_NUM_THREADS':'1'})
        need(q.returncode==0 and out.is_file(),(q.stderr+q.stdout).decode(errors='replace')[-750:])
        need(out.stat().st_size<=24*1024*1024,'Mesh worker response too large.')
        return decode(out.read_bytes())
def run(d):
    need(shape(d,('cases',)) and type(d['cases']) is list and 1<=len(d['cases'])<=24,'Invalid modeling job.')
    cases=d['cases'];seen=set();assessments={}
    for q in cases:
        need(shape(q,('id','mesh','operations')) and type(q['id']) is str and 1<=len(q['id'])<=48
             and q['id'].isascii() and all(c.isalnum() or c in '-_' for c in q['id']) and q['id'] not in seen
             and type(q['operations']) is list and 1<=len(q['operations'])<=12,'Invalid mesh edit case.')
        seen.add(q['id']);before=topology(q['mesh'])
        need(not any(before[k] for k in ('nonmanifold_edges','disconnected_vertex_fans','orientation_conflicts','degenerate_faces','collapsed_uv_faces')),
             'Input mesh fails manifold, winding, degeneracy or UV checks.')
        for x in q['operations']:edit_contract(x)
    raw=worker(cases);assets={};native=[]
    for q in cases:
        id_=q['id'];baseline=topology(q['mesh']);steps=[];rows=raw[id_]
        for i,row in enumerate(rows):
            result=topology(row['mesh'])
            need(not any(result[k] for k in ('nonmanifold_edges','disconnected_vertex_fans','orientation_conflicts','degenerate_faces','collapsed_uv_faces')),
                 f'{id_}/{row["op"]}: edit failed topology/UV validation: {result}')
            b=encode(row['mesh']);assets[f'meshes/{id_}-{i:02}.json']=b
            steps.append({**result,'op':row['op'],'sha256':sha(b),'projected_new_uv_faces':row['projected_new_uv_faces']})
        assessments[id_]={'before':baseline,'steps':steps}
        final=rows[-1]['mesh']
        if len(final['faces'])<=384 and all(len(f['verts'])==3 for f in final['faces']):
            positions=[];uv=[];tris=[]
            for face in final['faces']:
                j=len(positions);positions.extend(final['vertices'][a] for a in face['verts'])
                uv.extend(face['uv']);tris.append([j,j+1,j+2])
            b=gltf({'positions':positions,'uv':uv,'triangles':tris})
            with tempfile.TemporaryDirectory(prefix='mossmesh-runtime-') as td:
                w=Path(td);source=w/'runtime.gltf';target=w/'maquette.json';source.write_bytes(b)
                q=subprocess.run([str(ROOT/'build/engine'),'mesh','import','--in',str(source),'--out',str(target),'--json'],
                                 cwd=w,stdin=subprocess.DEVNULL,check=True,capture_output=True,timeout=12)
                r=decode(q.stdout);need(r['triangle_count']==len(tris),'Native mesh import modified triangle count.')
                native.append({'case':id_,'triangles':r['triangle_count'],'gltf_sha256':sha(b)})
                assets['runtime/'+id_+'.gltf']=b;assets['runtime/'+id_+'.maquette.json']=target.read_bytes()
    return {'schema':'mossrail.mossmesh/v1','backend':'Blender BMesh background (fixed worker)',
            'mesh_checks':'half-edge incidence, vertex fans, orientation, nonzero geometric and UV areas',
            'cases':assessments,'native_imports':native},assets
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',type=Path,required=True);p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with a.job.open('rb') as f:b=f.read(2*1024*1024+1)
        need(len(b)<=2*1024*1024,'Mesh job exceeds byte budget.')
        r,fs=run(decode(b))
        if not a.zip:sys.stdout.buffer.write(encode(r));return 0
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
            for n,v in sorted({**fs,'report.json':encode(r)}.items()):z.writestr(n,v)
        sys.stdout.buffer.write(b.getvalue());return 0
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as e:p.exit(2,encode({'error':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
