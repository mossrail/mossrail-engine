"""Fixed headless stack evaluator. Read-only input graph; typed modifier recipes only."""
import bpy,bmesh,json,sys,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from mesh_worker import make,record
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def obj(mesh,name):
    b=make(mesh);raw=bpy.data.meshes.new(name);b.to_mesh(raw);b.free()
    o=bpy.data.objects.new(name,raw);bpy.context.collection.objects.link(o)
    return o,raw
def evaluated(mesh, node, target):
    kind,p=node['kind'],node['params']
    if not node['enabled']:return mesh
    source,base=obj(mesh,'Control mesh');dep=None;lattice_data=None
    kinds={'mirror':'MIRROR','array':'ARRAY','solidify':'SOLIDIFY','bevel':'BEVEL','subdivision':'SUBSURF','lattice':'LATTICE',
           'bend':'SIMPLE_DEFORM','twist':'SIMPLE_DEFORM','shrinkwrap':'SHRINKWRAP','decimate':'DECIMATE'}
    mod=source.modifiers.new('Studio '+kind,kinds[kind])
    if kind=='mirror':
        mod.use_axis=tuple(x==p['axis'] for x in 'XYZ');mod.use_mirror_merge=p['merge'];mod.merge_threshold=.0001
    elif kind=='array':
        mod.count=p['count'];mod.use_relative_offset=False;mod.use_constant_offset=True;mod.constant_offset_displace=p['offset']
    elif kind=='solidify':
        mod.thickness=p['thickness'];mod.offset=0.;mod.use_rim=True
    elif kind=='bevel':
        mod.width=p['width'];mod.segments=p['segments'];mod.limit_method='ANGLE';mod.angle_limit=.25
    elif kind=='subdivision':
        mod.levels=p['levels'];mod.subdivision_type='CATMULL_CLARK'
    elif kind=='lattice':
        lattice_data=bpy.data.lattices.new('Moss deformation cage')
        lattice_data.points_u=lattice_data.points_v=lattice_data.points_w=2
        cage=bpy.data.objects.new('Studio local cage',lattice_data);bpy.context.collection.objects.link(cage)
        mins=[min(v[i] for v in mesh['vertices']) for i in range(3)];maxs=[max(v[i] for v in mesh['vertices']) for i in range(3)]
        cage.location=[(a+b)*.5 for a,b in zip(mins,maxs)];cage.scale=[max(.1,b-a) for a,b in zip(mins,maxs)]
        lattice_data.interpolation_type_u=lattice_data.interpolation_type_v=lattice_data.interpolation_type_w='KEY_LINEAR'
        for a,q in zip(lattice_data.points,p['offsets']):a.co_deform=[v+u for v,u in zip(a.co_deform,q)]
        dep=(cage,None);mod.object=cage
    elif kind in ('bend','twist'):
        mod.deform_method=kind.upper();mod.deform_axis=p['axis'];mod.angle=p['radians']
    elif kind=='shrinkwrap':
        dep=obj(target,'Studio projection target');mod.target=dep[0]
        mod.wrap_method='NEAREST_SURFACEPOINT';mod.offset=p['offset']
    elif kind=='decimate':
        mod.ratio=p['ratio'];mod.use_collapse_triangulate=True
    graph=bpy.context.evaluated_depsgraph_get();ev=source.evaluated_get(graph)
    stamped=ev.to_mesh(preserve_all_data_layers=True,depsgraph=graph)
    bm=bmesh.new();bm.from_mesh(stamped)
    try:
        if len(bm.verts)>4096 or len(bm.faces)>8192:raise ValueError('Modifier output exceeded topology budget.')
        data,_=record(bm)
        return data
    finally:
        bm.free();ev.to_mesh_clear();bpy.data.objects.remove(source,do_unlink=True);bpy.data.meshes.remove(base)
        if dep:
            bpy.data.objects.remove(dep[0],do_unlink=True)
            if dep[1]:bpy.data.meshes.remove(dep[1])
        if lattice_data:bpy.data.lattices.remove(lattice_data)
def evaluate(sources,ordered,cache):
    available=dict(sources); receipts={};miss=[];reuse=[]
    for node in ordered:
        m=available[node['input']];target=available[node['target']] if node['target'] else None
        key=digest({'kind':node['kind'],'params':node['params'],'enabled':node['enabled'],
                    'mesh':digest(m),'target':None if target is None else digest(target)})
        if key in cache:
            data=cache[key];reuse.append(node['id'])
        else:
            data=evaluated(m,node,target);cache[key]=data;miss.append(node['id'])
        available[node['id']]=data;receipts[node['id']]=digest(data)
    return available,{'misses':miss,'reused':reuse,'nodes':receipts}
args=sys.argv[sys.argv.index('--')+1:]
with open(args[0],encoding='utf8') as f:d=json.load(f)
store={};first,base=evaluate(d['sources'],d['ordered'],store)
updated={**d['sources'],d['edit']['source']:d['edit']['mesh']}
after,delta=evaluate(updated,d['ordered'],store)
cold,full=evaluate(updated,d['ordered'],{})
bake=d['apply'];stage={**updated,'$baked':after[bake]}
remaining=[]
for node in d['ordered']:
    if node['id']==bake:continue
    remaining.append({**node,'input':'$baked' if node['input']==bake else node['input'],
                      'target':'$baked' if node['target']==bake else node['target']})
frozen,fuse=evaluate(stage,remaining,{})
out={'baseline':base,'incremental':delta,'full':full,'selective':fuse,
     'source_hashes':{k:digest(v) for k,v in d['sources'].items()},'baked_mesh':after[bake],
     'output_before':first[d['output']],'output_after':after[d['output']],
     'output_full':cold[d['output']],'output_baked':frozen[d['output']],
     'step_meshes':{k:after[k] for k in delta['nodes']}}
with open(args[1],'x',encoding='utf8') as f:json.dump(out,f,separators=(',',':'),allow_nan=False)
