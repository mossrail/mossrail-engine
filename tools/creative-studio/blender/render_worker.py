"""Trusted fixed worker: declarative scene -> render files via Eevee/Cycles."""
import bpy,json,sys,time
from pathlib import Path
from mathutils import Vector
j,out=sys.argv[sys.argv.index('--')+1:];job=json.loads(Path(j).read_text());out=Path(out)
bpy.ops.wm.read_factory_settings(use_empty=True)
s=bpy.context.scene
s.render.resolution_x,s.render.resolution_y=job['size'];s.render.resolution_percentage=100
s.render.threads_mode='FIXED';s.render.threads=2
s.render.film_transparent=job['transparent']
s.view_settings.view_transform='Standard'
s.world=bpy.data.worlds.new("MossWorld");s.world.use_nodes=True
s.world.node_tree.nodes['Background'].inputs['Color'].default_value=(*job['world'],1)
s.world.node_tree.nodes['Background'].inputs['Strength'].default_value=.35
for i,d in enumerate(job['objects'],1):
    m=bpy.data.meshes.new(d['id']); m.from_pydata(d['vertices'],[],d['triangles']);m.update()
    o=bpy.data.objects.new(d['id'],m);s.collection.objects.link(o);o.pass_index=i
    mat=bpy.data.materials.new(d['id']);mat.use_nodes=True;mat.surface_render_method='DITHERED'
    p=mat.node_tree.nodes.get('Principled BSDF')
    p.inputs['Base Color'].default_value=(*d['base'],1)
    for key,sock in [('alpha','Alpha'),('roughness','Roughness'),('metallic','Metallic'),('emission','Emission Strength')]:
        p.inputs[sock].default_value=d[key]
    p.inputs['Emission Color'].default_value=(*d['base'],1)
    m.materials.append(mat)
for i,row in enumerate(job['lights']):
    light=bpy.data.lights.new('area'+str(i),'AREA');light.energy=row['energy'];light.color=row['rgb'];light.shape='DISK';light.size=row['radius']
    o=bpy.data.objects.new(light.name,light);s.collection.objects.link(o);o.location=row['position']
    o.rotation_euler=(Vector(row['target'])-o.location).to_track_quat('-Z','Y').to_euler()
def camera(row):
    c=bpy.data.cameras.new(row['id']); c.type=row['kind']
    if c.type=='ORTHO':c.ortho_scale=row['lens']
    else:c.lens=row['lens']
    o=bpy.data.objects.new(row['id'],c);s.collection.objects.link(o);o.location=row['position']
    o.rotation_euler=(Vector(row['target'])-o.location).to_track_quat('-Z','Y').to_euler()
    return o
cams={c['id']:camera(c) for c in job['cameras']}
v=s.view_layers[0];v.use_pass_z=True;v.use_pass_normal=True
s.use_nodes=True
result=[]
for r in job['profiles']:
    s.camera=cams[r['camera']]
    trace=r['kind']=='trace'
    s.render.engine='CYCLES' if trace else 'BLENDER_EEVEE_NEXT'
    v.use_pass_object_index=trace
    v.use_pass_diffuse_direct=trace
    if trace:
        s.cycles.device='CPU'
        s.cycles.samples=r['samples'];s.cycles.use_adaptive_sampling=False
        s.cycles.seed=773;s.cycles.max_bounces=4;s.cycles.use_denoising=False
    else:
        s.eevee.taa_render_samples=r['samples']
    nt=s.node_tree;nt.nodes.clear()
    base=nt.nodes.new('CompositorNodeRLayers');img=base.outputs['Image']
    if r['denoise']:
        den=nt.nodes.new('CompositorNodeBilateralblur');den.iterations=3;den.sigma_color=.2;den.sigma_space=2
        nt.links.new(img,den.inputs[0]);nt.links.new(base.outputs['Normal'],den.inputs[1]);img=den.outputs[0]
    if job['exposure']!=0:
        e=nt.nodes.new('CompositorNodeExposure'); e.inputs[1].default_value=job['exposure'];nt.links.new(img,e.inputs[0]);img=e.outputs[0]
    dest=nt.nodes.new('CompositorNodeComposite');nt.links.new(img,dest.inputs[0])
    raw=nt.nodes.new('CompositorNodeOutputFile');raw.base_path=str(out/r['id'])
    raw.format.file_format='OPEN_EXR';raw.format.color_depth='32';raw.format.color_mode='RGBA'
    raw.file_slots.clear()
    passes=['Depth','Normal']+(['IndexOB','DiffDir'] if trace else [])
    for k,source in [('Linear',base.outputs['Image']),('Composited',img)]+[(k,base.outputs[k]) for k in passes]:
        raw.file_slots.new(k);nt.links.new(source,raw.inputs[k])
    profile=out/r['id'];profile.mkdir()
    s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGBA';s.render.filepath=str(profile/'preview.png')
    for ob in job['objects']:bpy.data.objects[ob['id']].hide_render=ob['id'] in r.get('hidden',[])
    print("MOSS_PROFILE_START "+r["id"],flush=True)
    begin=time.perf_counter();bpy.ops.render.render(write_still=True)
    print("MOSS_PROFILE_END "+r["id"],flush=True)
    result.append({'id':r['id'],'engine':s.render.engine,'camera':r['camera'],'seconds':time.perf_counter()-begin,
      'bvh':str(s.cycles.debug_bvh_type) if trace else None,'samples':r['samples'],
      'denoise':'normal-guided bilateral' if trace and r['denoise'] else None,'hardware_vram_bytes':None,
      'device':'CPU' if trace else 'EGL software profile','passes':['Linear','Composited']+passes})
(out/'receipt.json').write_text(json.dumps({'blender':bpy.app.version_string,'profiles':result},indent=2)+'\n')
