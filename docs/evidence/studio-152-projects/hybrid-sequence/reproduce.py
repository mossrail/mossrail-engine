import hashlib,json,os,shutil,subprocess,time,sys
from pathlib import Path
from PIL import Image
import numpy as np
W=Path(sys.argv[1]).resolve()
P=Path(__file__).resolve().parent
sys.path.insert(0,str(W/'tools'))
from mossrail_creative_hybrid import render
from mossrail_creative_game_link import encode
t=time.perf_counter()
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
s=W/'demos/portable/ronda-neon-gerador'
provenance={}
for id_ in ('viajante','rua','guardiao'):
 f=s/'art/game'/f'{id_}.png';shutil.copyfile(f,P/f.name);provenance[f.name]=sha(f)
def quad(x,y,z,r,c,**kw):
 return dict(kind='mesh',vertices=[[x-r,-y,z],[x+r,-y,z],[x+r,y,z],[x-r,y,z]],triangles=[[0,1,2],[0,2,3]],rgba=c,**kw)
d={'size':[112,96],'camera':{'focus':[0,0,0],'towards_eye':[0,-.6,.8],'pixels_per_unit':20},'light':[-.4,-.6,1],
'layers':[{'kind':'plate','file':'rua.png','screen':[-96,-25],'depth':-50,'parallax':.35},quad(0,1.5,0,5,[.20,.22,.27,1],receives_shadow=True),quad(0,.55,.89,.92,[.18,.13,.34,1],casts_shadow=True),
{'kind':'sprite','file':'viajante.png','position':[0,0,0],'anchor':[7,30],'native_scale':1,'lit':False},
{'kind':'sprite','file':'guardiao.png','position':[2,.35,0],'anchor':[7,30], 'native_scale':1}]}
assets=[];visible=[];shadow=[]
for i,x in enumerate([-2,-1.6,-1.2,-.8,-.4,0,.4,.8,1.2,1.6,2,-2]):
 d['layers'][3]['position'][0]=x; d['camera']['focus'][0]=0 if i==11 else x/30
 r,ids,z,n,rec=render(d,P)
 im=Image.fromarray(r);im.save(P/f'frame-{i:02}.png');assets.append(im)
 visible.append(int((ids==4).sum()));shadow.append(rec['shadow_pixels'])
assert visible[0]==visible[10] and min(visible)<visible[0] and min(shadow)>100
assert sha(P/'frame-00.png')!=sha(P/'frame-06.png')
assets[0].save(P/'sequencia.png',save_all=True,append_images=assets[1:],duration=100,loop=0)
with Image.open(P/'sequencia.png') as im:
 assert im.n_frames==12 and all((im.seek(i),np.array_equal(np.asarray(im.convert('RGBA')),np.asarray(assets[i])))[1] for i in range(12))
p=P/'jogo';shutil.copytree(s,p)
m=json.loads((p/'project.json').read_text())
pal=np.array([list(bytes.fromhex(x[1:])) for x in m['palette']],dtype=np.int32)
sprite={'pivot_point':[0,0],'hitbox':[0,0,1,1],'frames':[]}
for im in assets:
 f=encode(im,pal,[0,0],[0,0,1,1])['frames'][0];f['frame_duration']=6;sprite['frames'].append(f)
m['sprites']['painel-hibrido']='sprites/hybrid-film.json'
m['layers'].append({'sprite':'painel-hibrido','at':[195,8],'scroll':[0,0]})
(p/'project.json').write_text(json.dumps(m))
so=p/'sprites/hybrid-film.json';so.write_text(json.dumps(sprite))
eng=W/'build/engine'
def native(name):
 cmd=[str(eng),'--project',str(p),'--frames','36','--out',str(P/name),'--scale','1','--screenshots','6']
 subprocess.run(cmd,check=True,capture_output=True,timeout=20);return cmd
commands=[native('jogando')]
original=so.read_bytes();sprite['frames']=sprite['frames'][:1];so.write_text(json.dumps(sprite))
commands.append(native('controle'));so.write_bytes(original)
def delta(frame):
 a,b=[np.asarray(Image.open(P/k/f'frame_{frame:05}.png').convert('RGBA')) for k in ('jogando','controle')]
 return int(np.any(a!=b,axis=2).sum())
same,diff=delta(0),delta(30)
assert same==0 and diff>0,(same,diff)
def frames(name):return json.loads((P/name/'telemetry.json').read_text())['frames']
assert frames('jogando')==frames('controle')
report={'section':152,'projeto':'sequencia-hibrida-25d','independent_execution':True,'workspace_clean_scope':'novo diretório, projeto copiado e exportado a partir de ferramentas existentes; binário do checkout não recompilado','seconds':round(time.perf_counter()-t,3),'frames_2d_rgba_verified':12,'native_playback_samples':6,'native_export_verified':True,'native_pixels_changed_vs_frozen':diff,'same_gameplay_telemetry':True,'sprite_visible_pixels_by_frame':visible,'shadow_pixels_min':min(shadow),'provenance':provenance,'commands':commands,'artifacts':{'apng':sha(P/'sequencia.png'),'sprite_native':sha(so)},'intervention':['copiar sources ImageGen existentes','compor cobertura, chão, câmera e trajetória em JSON','bake RGBA em cels indexadas de 6 ticks e anexar ao projeto Ronda Neon'],'failures':['Sem teste em hardware físico; exportação é sequência raster, não simulação 3D jogável; paleta nativa reduz RGB/alpha.']}
(P/'recibo.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))
