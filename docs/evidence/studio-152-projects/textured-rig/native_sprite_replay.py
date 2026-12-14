import hashlib,json,math,pathlib,shutil,subprocess,sys,time
from PIL import Image, ImageChops
p=pathlib.Path
d, clean=p(sys.argv[1]),p(sys.argv[2])
sha=lambda x:hashlib.sha256(x.read_bytes()).hexdigest()
base=clean/'demos/portable/ronda-neon'
engine=clean/'build/engine'
source=(base/'sprites/keeper.json').read_bytes()
project=json.loads((base/'project.json').read_bytes())
original=json.loads(source)
palette=[tuple(bytes.fromhex(c[1:])) for c in project['palette']]
chars='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'
report_dir=d/'replay'; report_dir.mkdir()
track=[1,5,10,15,20]
renders=[]
pix=[]
for i in track:
 q=d/f'courier-frame-{i:02}.png'
 im=Image.open(q).convert('RGBA')
 alpha=im.getchannel('A').point(lambda x:255 if x>=128 else 0)
 assert im.size==(40,40) and alpha.getbbox()
 rows=[''.join('.' if a<128 else chars[min(range(len(palette)),key=lambda j:(sum((x-y)**2 for x,y in zip((r,g,b),palette[j])),j))]
               for r,g,b,a in [im.getpixel((x,y)) for x in range(im.width)]) for y in range(im.height)]
 pix.append(rows)
 renders.append({'source_frame':i,'sha256':sha(q),'bounds':list(alpha.getbbox()),'colors':len(set(''.join(rows))-set('.'))})
assert len({tuple(r) for r in pix})==len(track)
pivot=[20,max(r['bounds'][3] for r in renders)-1]
commands=[]
for label in ('animated','frozen','original'):
 stage=report_dir/(label+'-input')
 shutil.copytree(base,stage)
 sprite={'pivot_point':pivot,'hitbox':original['hitbox'],'frames':[
  {'frame_duration':12,'pixels':rows if label=='animated' else pix[0]} for rows in pix]}
 if label!='original': (stage/'sprites/keeper.json').write_text(json.dumps(sprite,indent=2)+'\n')
 out=report_dir/label
 args=[engine,'--project',stage/'project.json','--input',stage/'input.json','--frames','200','--capture','1','--screenshots','12','--scale','1','--ecs','1','--visual-frame','48','--neutral-lighting','1','--out',out]
 t=time.perf_counter()
 run=subprocess.run(list(map(str,args)),capture_output=True,cwd=d,timeout=60)
 commands.append({'argv':list(map(str,args)),'seconds':round(time.perf_counter()-t,4),'exit':run.returncode})
 (report_dir/f'{label}.stdout').write_bytes(run.stdout);(report_dir/f'{label}.stderr').write_bytes(run.stderr)
 assert run.returncode==0,run.stderr
a,b=report_dir/'animated',report_dir/'frozen'

rows={}
for root in (a,b,report_dir/'original'):
 rows[root.name]=json.loads((root/'telemetry.json').read_bytes())
warnings_changed=0
for ra,rb in zip(rows['animated']['frames'],rows['frozen']['frames']):
 if ra.get('warnings')!=rb.get('warnings'):
  warnings_changed+=1
  assert all(x['type']=='sprite_overlap' for x in ra.get('warnings',[])+rb.get('warnings',[]))
def gameplay(telemetry):
 return {**telemetry,'frames':[{k:x for k,x in f.items() if k!='warnings'} for f in telemetry['frames']]}
assert gameplay(rows['animated'])==gameplay(rows['frozen'])==gameplay(rows['original'])

assert sha(a/'world.ecs.json')==sha(b/'world.ecs.json')==sha(report_dir/'original'/'world.ecs.json')
events=[(r['frame'],e) for r in json.loads((a/'telemetry.json').read_bytes())['frames'] for e in r['events'] if e['type'] in ('interact','goal')]
assert [(i,x['type']) for i,x in events]==[(19,'interact'),(178,'goal')],events
changed=[]
vis=json.loads((a/'visual.json').read_bytes())
cx,cy=next(e['screen_pivot'] for e in vis['entities'] if e['id']=='keeper')
for frame in [0,12,24,36,48]:
 name=f'frame_{frame:05}.png'
 aa,bb=[Image.open(f/name).convert('RGB') for f in (a,b)]
 diff=ImageChops.difference(aa,bb); box=diff.getbbox()
 count=sum(any(px) for px in diff.get_flattened_data())
 changed.append({'tick':frame,'changed_pixels':count,'bounds':box,'animated_sha256':sha(a/name),'frozen_sha256':sha(b/name)})
 if frame==0: assert count==0
 else:
  assert box and box[0]>=cx-20-2 and box[2]<=cx+20+2 and box[1]>=cy-pivot[1]-2 and box[3]<=cy+40-pivot[1]+2, (frame,box,pivot)
report={'schema':'mossrail.studio-benchmark-152-character-game/v1','source':'clean build baseline, user fixture previously generated ImageGen texture on reused courier geometry',
 'platform_limit':'GLB loaded/skinned/textured and rendered in Blender Workbench on CPU Mesa; flat timed 2D sprite validated natively, not interactive native 3D GLB skin playback.',
 'engine_sha256':sha(engine),'blender_software_render_seconds':float((d/'render-time.txt').read_text()),'source_glb_sha256':sha(p(__file__).resolve().parent/'courier-textured-rig.glb'),
 'sprites':renders,'pivot':pivot,'native_visual_report_at_48':vis,'sprite_width_height':[40,40],'timeline_ticks_per_pose':12,'source_native_hitbox':original['hitbox'],
 'texture_diff_same_pose_pixels':sum(any(t) for t in ImageChops.difference(Image.open(d/'courier-frame-20.png').convert('RGB'),Image.open(d/'courier-frame-20-no-texture.png').convert('RGB')).get_flattened_data()),
 'geometry_moved_vertices_between_frame_1_20':sum(math.dist(x,y)>1e-5 for x,y in zip(json.loads((d/'blender-geometry.json').read_bytes())[0]['vertices'],json.loads((d/'blender-geometry.json').read_bytes())[-1]['vertices'])),
 'same_gameplay_telemetry_and_ecs':True,'visual_overlap_warning_differing_frames':warnings_changed,'events':events,'display_diff':changed,'commands':commands}
assert report['texture_diff_same_pose_pixels']>50 and report['geometry_moved_vertices_between_frame_1_20']>0
(d/'game-evidence.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report))
