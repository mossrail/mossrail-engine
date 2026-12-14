#!/usr/bin/env python3
import hashlib,json,os,shutil,subprocess,sys,time
from pathlib import Path
import numpy as np
from PIL import Image
R=Path(sys.argv[1]).resolve(); D=Path(sys.argv[2]).resolve(); D.mkdir(exist_ok=False)
G=R/'demos/portable/ronda-neon-gerador'
engine=R/'build/engine'; cmds=[]
def canon(x):return (json.dumps(x,sort_keys=True,separators=(',',':'))+'\n').encode()
def load(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run(*a):
 t=time.perf_counter();subprocess.run(a,cwd=D,check=True,capture_output=True,text=True)
 cmds.append({'argv':[str(x) for x in a],'ms':round((time.perf_counter()-t)*1e3,2)})
def make(seed,tag):
 j={'seed':seed,'nodes':{'field':{'op':'noise','params':{'scale':.35,'amplitude':.15,'seed':51}},'terrain':{'op':'surface','in':['field'],'params':{'side':12,'size':5}}},'output':'terrain'}
 p=D/f'{tag}-graph.json';p.write_bytes(canon(j)); out=D/f'{tag}-mesh.json'
 run(sys.executable,R/'tools/mossrail_creative_geometry.py',p,out);return load(out)
def bake(doc,m):
 out=dict(doc); rows=[list(y) for y in doc['map']];solid=[]
 for idx,(_,_,z) in enumerate(m['output']['vertices']):
  ix=idx%12;iy=idx//12; x=ix+6;y=iy+5
  if 5<=y<=7 and 6<=x<=12 and rows[y][x]=='0' and z>0:
   rows[y][x]='2';solid.append([x,y,round(z,8)])
 out['map']=[''.join(y) for y in rows]
 # Isolate terrain collision: remove the NPC positioned directly in the test lane.
 out['actors']=[];return out,solid
ms=[make(109,'a'),make(109,'b'),make(110,'c')]
assert ms[0]['sha256']==ms[1]['sha256']!=ms[2]['sha256']
base=load(G/'project.json'); controls=D/'input.json';controls.write_bytes(canon({'events':[{'frame':0,'keys':['right']}]}))
projects=[]; traces=[]; imgs=[];maps=[]
for tag,mesh in zip('abc',ms):
 project=D/(tag+'-ronda');shutil.copytree(G,project);pro,solid=bake(base,mesh);maps.append(solid)
 (project/'project.json').write_bytes(canon(pro))
 dest=D/(tag+'-native');run(engine,'--project',project,'--frames','90','--input',controls,'--out',dest,'--scale','1')
 t=load(dest/'telemetry.json')['frames'];traces.append(t);imgs.append(dest/'screenshot.png');projects.append(sha(project/'project.json'))
def endpoint(t):return t[-1]['entities'][0]['pivot']
def count(t):return sum(bool(f['collisions']) for f in t)
assert projects[0]==projects[1]!=projects[2] and traces[0]==traces[1] and sha(imgs[0])==sha(imgs[1])
assert not [x for x,y,z in maps[0] if y==7] and [x for x,y,z in maps[2] if y==7]==[11,12],maps
p,q=map(endpoint,(traces[0],traces[2]))
assert p[0]>190 and q==[172,120],(p,q,count(traces[0]),count(traces[2]))
assert count(traces[2])>count(traces[0]),(count(traces[0]),count(traces[2]))
a,c=[np.asarray(Image.open(k).convert('RGBA')) for k in (imgs[0],imgs[2])]
diff=int(np.any(a!=c,axis=2).sum());assert diff>1000
refs={}
for name,digest in load(G/'art/PROVENIENCIA.json')['source_art'].items():
 f=G/'art/original'/name;assert sha(f)==digest;refs[name]=digest
r={'case':'procedural-scene','status':'validated','runtime':'Ronda Neon native 90-frame offscreen replay','clean_root_engine_sha256':sha(engine),
'seed_repeat':109,'seed_alternate':110,'mesh_repeat_sha256':ms[0]['sha256'],'mesh_alternate_sha256':ms[2]['sha256'],
'project_manifest_sha256':projects,'mesh_triangles':len(ms[0]['output']['triangles']),'placed_terrain_tiles':maps,
'player_final_pivot_109':p,'player_final_pivot_110':q,'collision_frames_109':count(traces[0]),'collision_frames_110':count(traces[2]),
'native_changed_pixels':diff,'native_capture_png_sha256':[sha(k) for k in imgs],
'imagegen_original_sha256':refs,'interventions':['Project assets copied into a new staging directory.','Apply threshold (z>0) to seed-derived MossGeometry vertices in a 7×3 world patch; use existing ImageGen rooftop tile atlas for new terrain.','Remove NPC on the eastbound test lane to isolate collision; retain existing movement and collision engine.'],
'failures':[],'unverified':['Manual play on a physical device.'],'commands':cmds,'operation_ms':round(sum(x['ms'] for x in cmds),2)}
(D/'receipt.json').write_bytes(canon(r))
print(r)
