"""Headless Blender geometry with fixed trusted worker and strictly data-only recipe."""
import json
import os
from pathlib import Path
import subprocess
from mossrail_document import Fault

BIN='/usr/bin/blender'
MARK=b'MOSSRAIL_MESH_RECEIPT '
WORKER=r'''
import bpy,bmesh,json,sys
args=json.load(open(sys.argv[sys.argv.index('--')+1],encoding='utf-8'))
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
def cube(extents,at):
    bpy.ops.mesh.primitive_cube_add(size=1,location=at)
    obj=bpy.context.object
    obj.scale=extents
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    return obj

def apply(obj,mod):
    bpy.context.view_layer.objects.active=obj
    if 'FINISHED' not in bpy.ops.object.modifier_apply(modifier=mod.name):
        raise RuntimeError('modifier refused')

def volume(mesh):
    obj=bmesh.new()
    try:
        obj.from_mesh(mesh)
        return obj.calc_volume(signed=False)
    finally: obj.free()

def describe(mesh):
    mesh.update()
    uv=mesh.uv_layers.new(name='TechnicalUV')
    for p in mesh.polygons:
        d=max(range(3),key=lambda i:abs(p.normal[i]))
        a,b=[i for i in range(3) if i!=d]
        for i in p.loop_indices:
            c=mesh.vertices[mesh.loops[i].vertex_index].co
            uv.data[i].uv=(c[a]/args['base'][a]+.5,c[b]/args['base'][b]+.5)
    mesh.calc_loop_triangles()
    if not mesh.loop_triangles or len(mesh.vertices)>512 or len(mesh.loop_triangles)>1024:
        raise RuntimeError('invalid diagnostic topology')
    # Tangent generation mutates Blender's corner CustomData. Snapshot
    # prior RNA collections before invoking it and only index plain lists.
    uv_name=uv.name
    coords=[list(item.uv) for item in uv.data]
    normals=[list(row.vector) for row in mesh.corner_normals] if hasattr(mesh,'corner_normals') else [list(row.normal) for row in mesh.loops]
    tris=[(list(t.vertices),list(t.loops)) for t in mesh.loop_triangles]
    positions=[list(v.co) for v in mesh.vertices]
    mesh.calc_tangents(uvmap=uv_name)
    tangents=[(list(row.tangent),row.bitangent_sign) for row in mesh.loops]
    def corner(i):
        return {'uv':coords[i],'normal':normals[i],'tangent':tangents[i][0],'sign':tangents[i][1]}
    return {'positions':positions,'triangles':[tri for tri,_ in tris],
            'corners':[[corner(i) for i in loops] for _,loops in tris]}


base=cube(args['base'],[0,0,0]); before=volume(base.data)
cutter=cube(args['cutter'],args['cut_at'])
mod=base.modifiers.new('DiagnosticDifference','BOOLEAN'); mod.operation='DIFFERENCE'; mod.solver='EXACT'; mod.object=cutter
apply(base,mod)
bpy.data.objects.remove(cutter,do_unlink=True)
after=volume(base.data)
triangulate=base.modifiers.new('DiagnosticTriangulate','TRIANGULATE')
apply(base,triangulate)
high=describe(base.data)
if args['lod']<1:
    mod=base.modifiers.new('DiagnosticLOD','DECIMATE');mod.ratio=args['lod'];mod.use_collapse_triangulate=True
    apply(base,mod)
lod=describe(base.data)
baked=[]
for i in range(args.get('bake_texels',0)):
    k=i%len(high['triangles']); a=((i%5)+1)/12; b=((i//5)%5+1)/12; w=[a,b,1-a-b]
    def interp(rows):
        return [sum(x*y for x,y in zip(axis,w)) for axis in zip(*rows)]
    tri=high['triangles'][k];corners=high['corners'][k]
    baked.append({'triangle':k,'weights':w,'position':interp([high['positions'][j] for j in tri]),
                  'uv':interp([r['uv'] for r in corners]),'normal':interp([r['normal'] for r in corners])})
print('MOSSRAIL_MESH_RECEIPT '+json.dumps({'backend':'blender-background','blender_version':bpy.app.version_string,
      'base_volume':before,'result_volume':after,'removed_volume':max(0.,before-after),
      'high':high,'lod':lod,'baked':baked},allow_nan=False,separators=(',',':')),flush=True)
'''

def need(ok,msg,code='MR_ART_BLENDER'):
    if not ok: raise Fault(code,msg)

def build(recipe):
    fields={'base','cutter','cut_at','lod'}
    need(type(recipe) is dict and fields<=recipe.keys()<=fields|{'bake_texels'},'Invalid Blender geometry recipe.')
    for key in ('base','cutter','cut_at'):
        row=recipe[key];lo=-1000 if key=='cut_at' else .01
        need(type(row) is list and len(row)==3 and all(type(x) in (int,float) and lo<=x<=1000 for x in row),
             'Invalid Blender geometry dimensions.')
    lod,n=recipe['lod'],recipe.get('bake_texels',0)
    need(type(lod) in (int,float) and .1<=lod<=1 and type(n) is int and 0<=n<=128,'Invalid LOD or sample count.')
    need(Path(BIN).is_file() and Path('/usr/bin/prlimit').is_file() and hasattr(os,'memfd_create'),
         'Blender background and Linux prlimit required.','MR_ART_BLENDER_DEPENDENCY')
    fds=[]
    try:
        for name,raw in [('script',WORKER.encode()),('recipe',json.dumps(recipe,allow_nan=False).encode())]:
            fd=os.memfd_create('mossrail-blender-'+name,os.MFD_CLOEXEC)
            fds.append(fd)
            with os.fdopen(os.dup(fd),'wb') as file:
                file.write(raw)
            os.lseek(fd,0,os.SEEK_SET)
        script,data=(f'/proc/self/fd/{fd}' for fd in fds)
        r=subprocess.run(['/usr/bin/prlimit','--as=4294967296','--cpu=15','--core=0','--',BIN,'--background',
                          '--factory-startup','--disable-autoexec','--threads','1','--python-exit-code','70',
                          '--python',script,'--',data],pass_fds=tuple(fds),stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=22,check=False,
                         env={'PATH':'/usr/bin:/bin','LC_ALL':'C.UTF-8','HOME':'/nonexistent','OMP_NUM_THREADS':'1'})
    except (OSError,subprocess.TimeoutExpired):
        raise Fault('MR_ART_BLENDER','Blender worker unavailable or over deadline.') from None
    finally:
        for fd in fds:
            os.close(fd)
    need(r.returncode==0 and len(r.stdout)<=2*1024**2,'Blender rejected the geometry or exceeded its work limit.')
    rows=[line[len(MARK):] for line in r.stdout.splitlines() if line.startswith(MARK)]
    need(len(rows)==1,'Blender did not return geometry.')
    return json.loads(rows[0])
