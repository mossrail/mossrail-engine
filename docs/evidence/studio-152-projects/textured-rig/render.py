import bpy, math, json, sys
from mathutils import Vector
from pathlib import Path
d=Path(sys.argv[sys.argv.index('--')+1]); root=Path(sys.argv[sys.argv.index('--')+2])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(root/'courier-textured-rig.glb'))
sc=bpy.context.scene
sc.render.engine='BLENDER_WORKBENCH'
sc.display.shading.light='STUDIO'
sc.display.shading.color_type='TEXTURE'
sc.display.shading.studiolight_rotate_z=.1
sc.display.shading.show_cavity=False
sc.display.shading.show_shadows=False
sc.display.shading.show_specular_highlight=False
sc.display.shading.show_object_outline=False
sc.display.render_aa='8'
sc.render.film_transparent=True
sc.render.image_settings.file_format='PNG'
sc.render.image_settings.color_mode='RGBA'
sc.view_settings.view_transform='Standard'
sc.view_settings.exposure=1.45
sc.render.resolution_x=40
sc.render.resolution_y=40
sc.render.resolution_percentage=100
c=bpy.data.cameras.new('benchmark-fixed-camera')
c.type='ORTHO'; c.ortho_scale=2.24
o=bpy.data.objects.new('benchmark-fixed-camera',c); sc.collection.objects.link(o);sc.camera=o
o.location=(.38,-6.2,1.87)
o.rotation_euler=(Vector((0,0,.96))-o.location).to_track_quat('-Z','Y').to_euler()
me=next(x for x in sc.objects if x.type=='MESH')
results=[]
for frame in [1,5,10,15,20]:
 sc.frame_set(frame)
 mesh=me.evaluated_get(bpy.context.evaluated_depsgraph_get())
 results.append({'frame':frame,'vertices':[tuple(mesh.matrix_world@v.co) for v in mesh.data.vertices]})
 sc.render.filepath=str(d/f'courier-frame-{frame:02}.png')
 bpy.ops.render.render(write_still=True)
(d/'blender-geometry.json').write_text(json.dumps(results))
sc.frame_set(20)
sc.display.shading.color_type='SINGLE'
sc.render.filepath=str(d/'courier-frame-20-no-texture.png')
bpy.ops.render.render(write_still=True)
