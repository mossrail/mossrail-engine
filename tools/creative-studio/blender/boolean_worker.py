"""Trusted headless exact-solver CSG and explicitly bounded repair."""
import bpy,bmesh,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from mesh_worker import make,record,tables
def obj(d,name):
    bm=make(d);mesh=bpy.data.meshes.new(name);bm.to_mesh(mesh);bm.free()
    o=bpy.data.objects.new(name,mesh);bpy.context.collection.objects.link(o);return o,mesh
def boolean(a,b,op):
    o,om=obj(a,'Operand A');p,pm=obj(b,'Operand B')
    m=o.modifiers.new('Moss CSG','BOOLEAN');m.operation='INTERSECT' if op=='intersection' else op.upper();m.solver='EXACT';m.object=p
    de=bpy.context.evaluated_depsgraph_get();ev=o.evaluated_get(de);out=ev.to_mesh(preserve_all_data_layers=True,depsgraph=de)
    cast=bmesh.new()
    try:
        cast.from_mesh(out)
        if not len(cast.faces):return {'mesh':None,'empty':True,'projected_uv_faces':0}
        d,count=record(cast);return {'mesh':d,'empty':False,'projected_uv_faces':count}
    finally:
        cast.free();ev.to_mesh_clear();bpy.data.objects.remove(o,do_unlink=True);bpy.data.objects.remove(p,do_unlink=True)
        bpy.data.meshes.remove(om);bpy.data.meshes.remove(pm)
def repair(a,opt):
    bm=make(a);old=len(bm.verts)
    bmesh.ops.remove_doubles(bm,verts=list(bm.verts),dist=opt['weld'])
    bmesh.ops.dissolve_degenerate(bm,edges=list(bm.edges),dist=opt['weld'])
    tables(bm);boundary=[e for e in bm.edges if e.is_boundary]
    if opt['hole_sides'] and boundary:bmesh.ops.holes_fill(bm,edges=boundary,sides=opt['hole_sides'])
    bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));tables(bm)
    d,count=record(bm);bm.free()
    return {'mesh':d,'welded_or_removed_vertices':old-len(d['vertices']),'input_boundary_edges_after_weld':len(boundary),
            'projected_uv_faces':count}
args=sys.argv[sys.argv.index('--')+1:]
with open(args[0],encoding='utf8') as f:cases=json.load(f)
out={}
for c in cases:
    out[c['id']]=repair(c['a'],c['repair']) if c['op']=='repair' else boolean(c['a'],c['b'],c['op'])
with open(args[1],'x',encoding='utf8') as f:json.dump(out,f,separators=(',',':'),allow_nan=False)
