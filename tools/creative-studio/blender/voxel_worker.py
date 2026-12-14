"""Fixed headless voxel remesh for the explicitly unmasked sculpt copy."""
import bpy,json,sys
args=sys.argv[sys.argv.index('--')+1:]
with open(args[0],encoding='utf8') as f:d=json.load(f)
m=bpy.data.meshes.new('Studio voxel input')
m.from_pydata(d['vertices'],[],d['triangles']);m.update()
o=bpy.data.objects.new('Voxel proof',m);bpy.context.collection.objects.link(o)
mod=o.modifiers.new('Studio voxel remesh','REMESH');mod.mode='VOXEL';mod.voxel_size=d['voxel_size'];mod.adaptivity=0
g=bpy.context.evaluated_depsgraph_get();ev=o.evaluated_get(g);mesh=ev.to_mesh()
mesh.calc_loop_triangles()
if len(mesh.vertices)>24000 or len(mesh.loop_triangles)>40000:raise ValueError('Voxel mesh output too large.')
out={'vertices':[list(v.co) for v in mesh.vertices],'triangles':[list(p.vertices) for p in mesh.loop_triangles]}
ev.to_mesh_clear()
with open(args[1],'x',encoding='utf8') as f:json.dump(out,f,separators=(',',':'),allow_nan=False)
