"""Trusted Blender background worker for allowlisted BMesh operations."""
import bpy
import bmesh
from mathutils import Vector
import json,sys

def tables(bm):
    for r in (bm.verts,bm.edges,bm.faces):r.index_update();r.ensure_lookup_table()
    bm.normal_update()
def make(d):
    bm=bmesh.new();vs=[bm.verts.new(v) for v in d['vertices']]
    uv=bm.loops.layers.uv.new('StudioUV')
    for f in d['faces']:
        face=bm.faces.new([vs[i] for i in f['verts']]);face.material_index=f['material']
        for loop,a in zip(face.loops,f['uv']):loop[uv].uv=a
    tables(bm);return bm
def edges(bm,keys):
    found=[]
    for u,v in keys:found.append(next(e for e in bm.verts[u].link_edges if bm.verts[v] in e.verts))
    if len(set(found))!=len(found):raise ValueError('Duplicate edge selection.')
    return found
def uv_repair(bm):
    layer=bm.loops.layers.uv.get('StudioUV') or bm.loops.layers.uv.new('StudioUV')
    count=0
    for f in bm.faces:
        coords=[loop[layer].uv[:] for loop in f.loops]
        area=sum(a*d-b*c for (a,b),(c,d) in zip(coords,coords[1:]+coords[:1]))*.5
        if abs(area)>1e-10:continue
        normal=f.normal
        drop=max(range(3),key=lambda k:abs(normal[k]))
        a,b=[j for j in range(3) if j!=drop]
        lo=[min(v.co[i] for v in f.verts) for i in (a,b)]
        span=[max(v.co[i] for v in f.verts)-lo[j] for j,i in enumerate((a,b))]
        if min(span)<1e-10:raise ValueError('Cannot project degenerate face UV.')
        for l in f.loops:l[layer].uv=[(l.vert.co[i]-lo[j])/span[j] for j,i in enumerate((a,b))]
        count+=1
    return count
def record(bm):
    tables(bm)
    add=uv_repair(bm)
    uv=bm.loops.layers.uv['StudioUV']
    return {'vertices':[list(v.co) for v in bm.verts],
            'faces':[{'verts':[v.index for v in f.verts],'uv':[list(l[uv].uv) for l in f.loops],
                      'material':f.material_index} for f in bm.faces]},add
def subdivision(bm,level):
    mesh=bpy.data.meshes.new('StudioControlMesh');bm.to_mesh(mesh)
    obj=bpy.data.objects.new('MossMesh temporary',mesh);bpy.context.collection.objects.link(obj)
    mod=obj.modifiers.new('Catmull Clark','SUBSURF');mod.subdivision_type='CATMULL_CLARK';mod.levels=level
    graph=bpy.context.evaluated_depsgraph_get();ev=obj.evaluated_get(graph)
    result=ev.to_mesh(preserve_all_data_layers=True,depsgraph=graph)
    new=bmesh.new();new.from_mesh(result)
    ev.to_mesh_clear();bpy.data.objects.remove(obj,do_unlink=True);bpy.data.meshes.remove(mesh);bm.free()
    tables(new);return new
def edit(bm,x):
    tables(bm);k=x['op']
    if k=='snap':
        step=x['step']
        for i in x['verts']:
            v=bm.verts[i];v.co=[round(c/step)*step for c in v.co]
    elif k=='inset':
        bmesh.ops.inset_individual(bm,faces=[bm.faces[i] for i in x['faces']],thickness=x['distance'],use_even_offset=True)
    elif k=='extrude':
        f=bm.faces[x['face']];n=f.normal.copy();closed=all(e.is_manifold for e in f.edges)
        r=bmesh.ops.extrude_face_region(bm,geom=[f,*f.edges],use_keep_orig=False)
        v=[a for a in r['geom'] if isinstance(a,bmesh.types.BMVert)]
        bmesh.ops.translate(bm,verts=v,vec=n*x['distance'])
        # The original selected face must not remain inside a closed extrusion.
        if closed and f.is_valid:bmesh.ops.delete(bm,geom=[f],context='FACES_ONLY')
    elif k=='bevel':
        bmesh.ops.bevel(bm,geom=edges(bm,x['edges']),offset=x['distance'],segments=x['segments'],affect='EDGES',offset_type='OFFSET')
    elif k=='bridge':
        bmesh.ops.bridge_loops(bm,edges=edges(bm,x['edges']),use_pairs=False,use_merge=False)
    elif k=='merge':
        vv=[bm.verts[i] for i in x['verts']]
        mean=sum([v.co for v in vv],Vector())/len(vv)
        if max((v.co-mean).length for v in vv)>x['tolerance']:raise ValueError('Merge exceeds tolerance.')
        bmesh.ops.pointmerge(bm,verts=vv,merge_co=mean)
    elif k=='dissolve':
        bmesh.ops.dissolve_edges(bm,edges=edges(bm,x['edges']),use_verts=False,use_face_split=False)
    elif k=='knife':
        f=bm.faces[x['face']];v=[bm.verts[i] for i in x['anchors']]
        if any(a not in f.verts for a in v) or any(v[1] in e.verts for e in v[0].link_edges):raise ValueError('Knife chord must join nonadjacent vertices of one face.')
        bmesh.utils.face_split(f,*v)
    elif k=='loop-cut':
        bag=set(edges(bm,[x['edge']]));todo=list(bag)
        while todo:
            e=todo.pop()
            for f in e.link_faces:
                if len(f.verts)!=4:continue
                op=next(v for v in f.edges if all(i not in e.verts for i in v.verts))
                if op not in bag:bag.add(op);todo.append(op)
        bmesh.ops.subdivide_edges(bm,edges=sorted(bag,key=lambda e:e.index),cuts=1,use_grid_fill=True,use_only_quads=True)
    elif k=='triangulate':
        bmesh.ops.triangulate(bm,faces=list(bm.faces),quad_method='BEAUTY',ngon_method='BEAUTY')
    elif k=='catmull-clark':return subdivision(bm,x['levels'])
    else:raise ValueError('Unknown operation.')
    tables(bm);return bm
if __name__=='__main__':
    args=sys.argv[sys.argv.index('--')+1:]
    with open(args[0],encoding='utf8') as f:items=json.load(f)
    out={}
    for row in items:
        bm=make(row['mesh']);ops=[]
        for x in row['operations']:
            bm=edit(bm,x)
            if len(bm.verts)>4096 or len(bm.faces)>8192:raise ValueError('BMesh output complexity exceeded.')
            mesh,a=record(bm);ops.append({'op':x['op'],'mesh':mesh,'projected_new_uv_faces':a})
        out[row['id']]=ops
        bm.free()
    with open(args[1],'x',encoding='utf8') as f:json.dump(out,f,separators=(',',':'),allow_nan=False)
