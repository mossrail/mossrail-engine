"""Block out, audit, and import modular geometry through the native engine."""
import argparse
import base64
import io
import math
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from mossrail_document import Workspace, Fault, decode, encode, sha
from mossrail_studio_art_bible import integer, keys, require, slug
from mossrail_studio_geometry_audit import audit, weld
from mossrail_studio_geometry_lod import lod_layers, bake_normals
from mossrail_studio_geometry_usd import parse_usda

ROOT=Path(__file__).resolve().parents[1]
PALETTE={'base':[.19,.29,.34,1.],'beams':[.12,.43,.49,1.],
         'trim':[.83,.47,.15,1.],'detail':[.44,.25,.12,1.]}
# Wound outward; each face has its own non-overlapping UV chart.
FACES=((0,3,2,1),(4,5,6,7),(0,4,7,3),(1,2,6,5),(0,1,5,4),(3,7,6,2))


def vec(v,n):
    return type(v) is list and len(v)==n and all(type(x) in (int,float) and math.isfinite(x) and abs(x)<=10000 for x in v)


def blockout(d):
    require(keys(d,('meters_per_unit','pivot','parts')) and type(d['meters_per_unit']) in (int,float)
            and .0001<=d['meters_per_unit']<=100 and vec(d['pivot'],3)
            and type(d['parts']) is list and 1<=len(d['parts'])<=16, 'Invalid blockout dimensions.')
    unit=d['meters_per_unit']
    parts=d['parts']; vertex,uv,tri,tags=[],[],[],[]
    charts=math.ceil(math.sqrt(6*len(parts)))
    seen=set()
    colliders=[]
    for pi,p in enumerate(parts):
        require(keys(p,('id','min','max','layer','collider')) and slug(p['id']) and p['id'] not in seen
                and vec(p['min'],3) and vec(p['max'],3) and all(b>a for a,b in zip(p['min'],p['max']))
                and type(p['layer']) is str and p['layer'] in PALETTE and type(p['collider']) is bool,
                'Invalid duplicate or degenerate blockout module.')
        seen.add(p['id'])
        lo,hi=([round((v-o)*unit,8) for v,o in zip(p[k],d['pivot'])] for k in ('min','max'))
        if p['collider']:
            colliders.append({'part':p['id'],'type':'aabb','min_m':lo,'max_m':hi})
        box=[(x,y,z) for z in (lo[2],hi[2]) for x,y in
             [(lo[0],lo[1]),(hi[0],lo[1]),(hi[0],hi[1]),(lo[0],hi[1])]]
        for fi,face in enumerate(FACES):
            n=pi*6+fi; cy,cx=divmod(n,charts)
            a=len(vertex)
            vertex.extend(list(box[i]) for i in face)
            uv.extend([(cx+ox)/charts,(cy+oy)/charts] for ox,oy in ((.08,.08),(.92,.08),(.92,.92),(.08,.92)))
            tri.extend([[a,a+1,a+2],[a,a+2,a+3]])
            tags.extend([p['layer'],p['layer']])
    return {'positions':vertex,'triangles':tri,'uv':uv,'layers':tags},colliders


def gltf(mesh):
    pos,uv=mesh['positions'],mesh['uv']
    faces=mesh['triangles']
    require(1<=len(pos)<=4096 and 1<=len(faces)<=384 and len(uv)==len(pos),'Mesh exceeds native import budgets.')
    positions=b''.join(struct.pack('<3f',*v) for v in pos)
    texcoords=b''.join(struct.pack('<2f',*v) for v in uv)
    tags=mesh.get('layers',['base']*len(mesh['triangles']))
    content=positions+texcoords
    access=[{'bufferView':0,'componentType':5126,'count':len(pos),'type':'VEC3',
             'min':[min(p[i] for p in pos) for i in range(3)],'max':[max(p[i] for p in pos) for i in range(3)]},
            {'bufferView':1,'componentType':5126,'count':len(pos),'type':'VEC2'}]
    views=[{'buffer':0,'byteOffset':0,'byteLength':len(positions),'target':34962},
           {'buffer':0,'byteOffset':len(positions),'byteLength':len(texcoords),'target':34962}]
    primitives=[]
    for name in sorted(set(tags)):
        idx=[i for f,k in zip(faces,tags,strict=True) if k==name for i in f]
        raw=struct.pack('<'+'H'*len(idx),*idx)
        views.append({'buffer':0,'byteOffset':len(content),'byteLength':len(raw),'target':34963})
        access.append({'bufferView':len(views)-1,'componentType':5123,'count':len(idx),'type':'SCALAR'})
        primitives.append({'attributes':{'POSITION':0,'TEXCOORD_0':1},'indices':len(access)-1,
                           'material':list(PALETTE).index(name),'mode':4})
        content+=raw+b'\0'*(-len(raw)%4)
    mat=[{'name':n,'pbrMetallicRoughness':{'baseColorFactor':v,'metallicFactor':0.0,'roughnessFactor':0.8}}
         for n,v in PALETTE.items()]
    return encode({'asset':{'version':'2.0','generator':'Mossrail Studio Blockout'},'scene':0,'scenes':[{'nodes':[0]}],
                   'nodes':[{'mesh':0}],'meshes':[{'primitives':primitives}],'materials':mat,'bufferViews':views,
                   'accessors':access,'buffers':[{'byteLength':len(content),
                   'uri':'data:application/octet-stream;base64,'+base64.b64encode(content).decode()}]})


def invoke(w,args):
    p=subprocess.run([str(w.engine),*map(str,args)],stdin=subprocess.DEVNULL,capture_output=True,timeout=30)
    require(not p.returncode,'Native mesh import or render failed.', error=p.stderr.decode(errors='replace')[:350])
    return p.stdout


def turntable(w,data,ext,work,branch,render=True,views=8):
    source=work/(branch+ext);source.write_bytes(data)
    stage=work/(branch+'.maquette.json')
    rt=decode(invoke(w,['mesh','import','--in',source,'--out',stage,'--json']))
    assets={branch+ext:data}
    doc=decode(stage.read_bytes())
    if render:
        doc['views']=[{'id':f'angle-{i:02d}','yaw':round(360*i/views,3),'pitch':20} for i in range(views)]
        stage.write_bytes(encode(doc))
        store=work/(branch+'-views')
        invoke(w,['workshop','maquette','--in',stage,'--out',store])
        assets.update({branch+'/'+f.name:f.read_bytes() for f in store.glob('*.png')})
    return rt,assets


def strip(mesh):
    return {k:mesh[k] for k in ('positions','triangles','uv')}


def run(w,d,draw=True):
    require(keys(d,('blockout','usd','lods','texture','max_triangles','weld_tolerance','views'))
            and integer(d['texture'],16,256) and integer(d['max_triangles'],12,384)
            and integer(d['views'],4,16) and type(d['weld_tolerance']) in (int,float)
            and 0<=d['weld_tolerance']<=0.2, 'Invalid local geometry job.')
    authored, colliders=blockout(d['blockout'])
    require(len(authored['triangles'])<=d['max_triangles'],'Blockout exceeds triangle budget.')
    tex=(d['texture'],d['texture'])
    detail=audit(strip(authored),tex)
    require(not detail['degenerate_triangles'] and not detail['degenerate_uv_triangles'] and
            not detail['non_manifold_edges'] and not detail['winding_conflicts'],
            'Blockout failed the authored-index geometry or UV gate.')
    topology=weld({**strip(authored),'uv':[[0,0] for _ in authored['positions']]},0)['mesh']
    topology_audit=audit(topology,tex)
    topology={k:topology_audit[k] for k in ('vertices','triangles','boundary_edges','non_manifold_edges','winding_conflicts')}
    require(not topology['non_manifold_edges'] and not topology['winding_conflicts'],
            'Geometry has a positional non-manifold or winding conflict.')
    repairs=weld(strip(authored),d['weld_tolerance'])
    lods=lod_layers(authored,d['lods'])
    bake, b_report=bake_normals(strip(authored),*tex)
    require(b_report['ok'],'Object-space normal bake has degenerate or overlapping interiors.')
    usd=d['usd']
    require(keys(usd,('path','sha256')) and type(usd['path']) is str and usd['path'].endswith('.usda'),
            'Expected a pinned self-contained USDA.')
    payload=w.read(usd['path'],512*1024)[0];require(sha(payload)==usd['sha256'],'USDA pin mismatch.')
    interchange=parse_usda(payload)
    require(interchange.get('uv') is not None,'The USDA geometry workflow needs vertex UVs.')
    usd_audit=audit(strip(interchange),tex)
    with tempfile.TemporaryDirectory(prefix='mossrail-blockout-') as tmp:
        work=Path(tmp)
        n,n_assets=turntable(w,gltf(authored),'.gltf',work,'modular',draw,d['views'])
        u,u_assets=turntable(w,gltf(interchange),'.gltf',work,'from-usd',draw,4)
        lod_native={}
        for level in lods['levels'][1:]:
            lower,data=turntable(w,gltf(level['mesh']),'.gltf',work,'lod-'+level['id'],False)
            require(lower['triangle_count']==level['face_count'],'LOD import count changed.')
            lod_native[level['id']]=lower
            n_assets.update(data)
    require(n['triangle_count']==len(authored['triangles']) and u['triangle_count']==len(interchange['triangles']),
            'Native import report has an unexpected triangle count.')
    baked=io.BytesIO();bake.save(baked,format='PNG')
    return {'schema':'mossrail.studio-geometry/v1','source_units_to_m':d['blockout']['meters_per_unit'],
            'pivot_source_units':d['blockout']['pivot'],'collider_aabbs':colliders,'modular_audit':detail,'positional_topology':topology,
            'weld':repairs['receipt'],'lod':lods,'normal_bake':b_report,'native_gltf':n,'native_lods':lod_native,
            'usd_source':interchange['metadata'],'usd_audit':usd_audit,'native_usd_converted':u,
            'runtime_path':'native headless mesh import and maquette raster, not dynamic gameplay physics'},{
                **n_assets,**u_assets,'object-normals.png':baked.getvalue()}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--job',required=True)
    p.add_argument('--zip',action='store_true')
    o=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:
            review,files=run(w,decode(w.read(o.job,192*1024)[0]),o.zip)
        if o.zip:
            out=io.BytesIO()
            with zipfile.ZipFile(out,'w') as z:
                z.writestr(zipfile.ZipInfo('review.json'),encode(review))
                for name,data in sorted(files.items()):
                    z.writestr(zipfile.ZipInfo(name),data)
            sys.stdout.buffer.write(out.getvalue())
        else:
            sys.stdout.buffer.write(encode(review))
    except (Fault,OSError,ValueError,subprocess.TimeoutExpired) as e:
        p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())


if __name__=='__main__':main()
