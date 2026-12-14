from collections import Counter
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import hashlib, json, shutil, subprocess, sys, time
from PIL import Image,ImageChops

ROOT=Path(sys.argv[1]); OUT=Path(sys.argv[2]); OUT.mkdir()
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_creative_tile import run
from mossrail_document import Workspace

engine=ROOT/'build/engine'
asset_root=ROOT/'demos/portable/ronda-neon-gerador'
plan=json.loads((ROOT/'fixtures/studio-grade/mosstile/ronda-map.json').read_bytes())
write=lambda p,v:p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
hash_bytes=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert plan['mode']=='square' and plan['tile']==32
base=deepcopy(plan); base['edits']=[]
fixed=deepcopy(plan)
fixed['edits'].append({'op':'paint','plane':[112,48],'terrain':'.'})
with Workspace(ROOT,engine,read_only=True) as w:
 traces={key:run(w,d)[0] for key,d in [('open',base),('blocked',plan),('restored',fixed)]}
assert [len(x['nav_after']) for x in traces.values()]==[5,0,5]
assert traces['blocked']['edits'][0]['cell']==traces['restored']['edits'][-1]['cell']
write(OUT/'mosstile-receipts.json',traces)
atlas=ROOT/plan['atlas']['path']
assert hash_bytes(atlas)==plan['atlas']['sha256']
with Image.open(atlas) as im:
 cels={key:im.convert('RGBA').crop((x,y,x+32,y+32)) for key,(x,y) in plan['cels'].items()}
# Apply actual exported atlas-retouch evidence to the named source cel and texel.
source_before={k:im.copy() for k,im in cels.items()}
retouched={k:im.copy() for k,im in cels.items()}
edit_positions=[]
for e in traces['blocked']['edits']:
 if e['kind']!='atlas': continue
 planned=next(q for q in plan['edits'] if q['op']=='tile-pixel')
 retouched[e['cel']].putpixel(tuple(e['pixel']),tuple(bytes.fromhex(planned['color'])))
 edit_positions.append((e['cel'],tuple(e['pixel'])))
assert edit_positions and all(0<x<31 and 0<y<31 for _,(x,y) in edit_positions)
seam=(22,31,45,255)
edge=lambda x,y: x in (0,31) or y in (0,31)
def repair(src):
 im=src.copy()
 for y in range(32):
  for x in range(32):
   if edge(x,y): im.putpixel((x,y),seam)
 return im
repair_sets={mode:{k:repair(im) for k,im in group.items()}
             for mode,group in [('open',source_before),('blocked',retouched),('restored',retouched)]}
proof={}
for name,group in repair_sets.items():
 folder=OUT/(name+'-cels');folder.mkdir()
 before=source_before if name=='open' else retouched
 interior=ring=0
 for k,img in group.items():
  img.save(folder/(k+'.png'))
  for y in range(32):
   for x in range(32):
    different=img.getpixel((x,y))!=before[k].getpixel((x,y))
    if edge(x,y):ring+=different
    else:interior+=different
 mismatch=0
 pairs=0
 for a in group.values():
  for b in group.values():
   for i in range(32):
    mismatch+=int(a.getpixel((31,i))!=b.getpixel((0,i)))+int(a.getpixel((i,31))!=b.getpixel((i,0)))
    pairs+=2
 assert interior==mismatch==0
 proof[name]={'rgba_ring_changed_pixels':ring,'rgba_unchanged_interior_pixels':len(group)*900,
              'rgba_interior_changed_pixels':interior,'seam_pairs':pairs,'seam_mismatches':mismatch}
write(OUT/'seam-audit.json',proof)

template=json.loads((asset_root/'project.json').read_bytes())
palette=[tuple(bytes.fromhex(x[1:])) for x in template['palette']]
# Preserve the source project palette so the existing protagonist keeps its exact colors.
alphabet='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz+/'
@lru_cache(maxsize=4096)
def indexed(rgb):
 return alphabet[min(range(64),key=lambda i:sum((a-b)**2 for a,b in zip(rgb,palette[i])))]
def sprite(im,pivot=(0,0)):
 rows=[''.join(indexed(im.getpixel((x,y))[:3]) if im.getpixel((x,y))[3]>=128 else '.' for x in range(im.width)) for y in range(im.height)]
 return {'pivot_point':list(pivot),'hitbox':[0,0,1,1],'frames':[{'pixels':rows,'frame_duration':60}]}
run_rows=[]
def invoke(name,project_dir,frame=None):
 argv=[str(engine),'--project',str(project_dir/'project.json'),'--frames','120','--input',str(project_dir/'input.json'),'--out',str(OUT/name),'--scale','1']
 if frame is not None: argv+=['--visual-frame',str(frame)]
 start=time.monotonic(); p=subprocess.run(argv,cwd=OUT,capture_output=True,timeout=20)
 run_rows.append({'name':name,'argv':argv,'duration_ms':round((time.monotonic()-start)*1000),'exit':p.returncode})
 (OUT/(name+'.stderr')).write_bytes(p.stderr)
 if p.returncode: raise RuntimeError(p.stderr.decode())
 return json.loads((OUT/name/'telemetry.json').read_bytes())['frames']
def gen(name,mode,cover):
 p=deepcopy(template)
 p['palette']=['#'+bytes(rgb).hex() for rgb in palette]
 p['layers']=[]; p['actors']=[]; p['sprites']={'wanderer':template['sprites']['wanderer']}
 p['player']['at']=[16,48];p['goal']=[144,48];p['background']=0
 matches={tuple(i['cell']):i for i in traces[mode]['frames'][0]['tiles']}
 p['map']=[''.join(('11' if matches[x,y]['collision'] else '00') for x in range(5)) for y in range(3) for _ in range(2)]
 p['visual_map']=['0'*10 for row in p['map']]
 project_dir=OUT/(name+'-project');project_dir.mkdir()
 for k in ('music','sfx','sprites'):
  shutil.copytree(asset_root/k,project_dir/k)
 for k,img in repair_sets[mode].items():
  ident='moss-'+k; p['sprites'][ident]='sprites/'+ident+'.json'
  write(project_dir/p['sprites'][ident],sprite(img))
 for (x,y),r in sorted(matches.items()):
  p['layers'].append({'sprite':'moss-'+r['cel'],'at':[x*32,y*32],'repeat_x':False,'repeat_y':False})
 depth=[(x,y,r['cel']) for (x,y),r in matches.items() if r['height']>plan['actor']['z']]
 assert depth==[(2,1,'cover')]
 if cover:
  x,y,cel=depth[0]; key='moss-cover-foreground'
  p['sprites'][key]='sprites/'+key+'.json'
  write(project_dir/p['sprites'][key],sprite(repair_sets[mode][cel],(0,31)))
  p['actors']=[{'id':'mosstile-cover','sprite':key,'at':[x*32,y*32+31],'effect':'none','amplitude':0}]
 write(project_dir/'project.json',p)
 write(project_dir/'input.json',{'events':[{'frame':0,'keys':['right']}]})
 return project_dir,p['map']
worlds={key:gen(key,key,True) for key in traces}
assert worlds['open'][1]==worlds['restored'][1]!=worlds['blocked'][1]
records={key:invoke(key,path) for key,(path,_) in worlds.items()}
starts=[r[0]['entities'][0]['pivot'] for r in records.values()]
assert starts[0]==starts[1]==starts[2]
goal=lambda rows:[r['frame'] for r in rows if any(e['type']=='goal' for e in r['events'])]
positions=lambda rows:[f['entities'][0]['pivot'] for f in rows]
final={k:{'goal_events':goal(v),'final_goal':v[-1]['goal'],
          'last_position':positions(v)[-1],'collision_count':sum(len(f['collisions']) for f in v)} for k,v in records.items()}
assert final['open']['final_goal'] and final['restored']['final_goal'] and not final['blocked']['final_goal']
assert goal(records['open'])==goal(records['restored']) and positions(records['open'])==positions(records['restored'])
assert final['blocked']['collision_count'] and final['blocked']['last_position'][0]<96
near=min(records['open'],key=lambda f:abs(f['entities'][0]['pivot'][0]-80))['frame']
with_cover=invoke('with-cover',worlds['open'][0],near)
without,_=gen('without-cover','open',False)
without_cover=invoke('without-cover',without,near)
assert positions(with_cover)==positions(without_cover) and goal(with_cover)==goal(without_cover)
vis=[]
for k in ('with-cover','without-cover'):
 report=json.loads((OUT/k/'visual.json').read_bytes())
 vis.append(next(e for e in report['entities'] if e['id']=='player'))
assert vis[0]['covered_by_other_sprites']>0 and not vis[1]['covered_by_other_sprites']
assert vis[0]['topmost_sprite_pixels']<vis[1]['topmost_sprite_pixels']
open_png=Image.open(OUT/'open'/'screenshot.png').convert('RGB')
restored_png=Image.open(OUT/'restored'/'screenshot.png').convert('RGB')
delta=ImageChops.difference(open_png,restored_png)
rgb_delta=delta.tobytes()
changed=[(i//3%open_png.width,i//3//open_png.width)
         for i in range(0,len(rgb_delta),3) if any(rgb_delta[i:i+3])]
assert changed==[(16,48),(48,48),(112,48),(144,48)],changed

write(OUT/'playable-bridge-receipt.json',{'engine_sha256':hash_bytes(engine),'source_atlas_sha256':hash_bytes(atlas),
 'runs':run_rows,'gameplay':final,'occlusion':{'frame':near,'with_cover':vis[0],'without_cover':vis[1],
 'identical_native_player_paths':True},'source_tile_px':32,'native_collision_tile_px':16,'mode':'explicit offline square projection, not a runtime or all-modes adapter',
 'palette_note':'bounded native indexed projection; shared edges preserved exactly in game after quantization, edited color quantized; decoded RGBA interiors remain exact in repair evidence; not promised for indexed game.',
 'seams':proof,'edited_atlas_texel':edit_positions, 'native_edited_screen_pixels':changed})
