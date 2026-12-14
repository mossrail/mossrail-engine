#!/usr/bin/env python3
"""Project actual 3D joint animation with rigid geometry per joint (no skinning)."""
import argparse
import itertools
import json
import math
from pathlib import Path
import subprocess

parser=argparse.ArgumentParser()
parser.add_argument('engine',type=Path)
parser.add_argument('output',type=Path)
args=parser.parse_args()
engine=args.engine.resolve()
out=args.output
out.mkdir(parents=True,exist_ok=False)

def quat(axis,degrees):
    half=math.radians(degrees)/2
    return [math.sin(half) if i==axis else 0 for i in range(3)]+[math.cos(half)]
def joint(id,parent,translation):
    return {'id':id, 'parent':parent, 'rest':{'translation':translation}}
def rotation(id,axis,keys):
    return {'joint':id,'rotation':{'keys':[[t,quat(axis,d)] for t,d in keys]}}
def run(*command):
    return json.loads(subprocess.check_output([str(engine),*map(str,command)], text=True))
joints=[
    joint('root',None,[0,0,0]),joint('head','root',[0,1.16,.05]),
    joint('armL','root',[-.66,.68,0]), joint('armR','root',[.66,.68,0]),
    joint('forearmR','armR',[0,-.54,0]),
    joint('legL','root',[-.28,-.43,0]), joint('legR','root',[.28,-.43,0]),
]
clip={'version':1,'duration':2,'loop':True,'joints':joints,'tracks':[
    {'joint':'root','translation':{'keys':[[0,[0,0,0]],[.45,[0,.1,0]],[1.25,[0,.08,0]],[2,[0,0,0]]]}},
    rotation('head',1,[(0,-12),(.65,10),(1.3,-6),(2,-12)]),
    rotation('armL',2,[(0,-17),(.8,-13),(2,-17)]),
    rotation('armR',2,[(0,15),(.45,145),(1.3,145),(2,15)]),
    rotation('forearmR',2,[(0,0),(.45,4),(.7,-24),(.95,23),(1.2,-24),(1.4,9),(2,0)]),
    rotation('legL',0,[(0,0),(.8,-6),(2,0)]),
    rotation('legR',0,[(0,0),(.8,5),(2,0)])]}
(out/'character.clip.json').write_text(json.dumps(clip,indent=2)+'\n')
materials={
    'ink':['#121b32','#25324d','#394b68'],
    'blue':['#21415c','#397186','#68acaa'],
    'cap':['#315874','#56a4a7','#a1d3b6'],
    'skin':['#85504d','#cd9370','#efbb8c'],
    'gold':['#924e3a','#d78e52','#f7c671'],
    'metal':['#464e66','#6f8498','#a8bcc0'],
    'pack':['#573f61','#8a5570','#cb727b'],
}
# Each panel is a real local xyz cuboid; attachment is rigid to the named joint.
boxes=[]
def box(id,material,lo,hi): boxes.append(dict(joint=id,material=material,min=lo,max=hi))
box('root','blue',[-.54,-.43,-.32],[.54,.68,.32])
box('root','ink',[-.57,-.22,-.34],[.57,-.08,.34])
box('root','gold',[-.09,-.23,.32],[.09,-.06,.39])
box('root','pack',[-.42,-.15,-.55],[.42,.59,-.29])
box('root','gold',[-.45,-.03,.29],[-.35,.58,.37])
box('root','gold',[.35,-.03,.29],[.45,.58,.37])
box('head','skin',[-.39,-.31,-.28],[.39,.39,.33])
box('head','ink',[-.23,-.04,.32],[-.15,.07,.37])
box('head','ink',[.10,-.04,.32],[.18,.07,.37])
box('head','skin',[-.05,-.13,.33],[.05,-.055,.39])
box('head','cap',[-.5,.18,-.42],[.5,.46,.43])
box('head','cap',[-.39,.45,-.3],[.39,.62,.3])
box('head','gold',[-.47,.27,.41],[-.27,.4,.46])
box('head','ink',[-.46,.12,-.36],[-.37,.27,.32])
box('head','ink',[.37,.12,-.36],[.46,.27,.32])
box('armL','blue',[-.15,-.5,-.14],[.15,.11,.14])
box('armL','skin',[-.145,-.67,-.14],[.145,-.43,.14])
box('armR','blue',[-.15,-.59,-.14],[.15,.11,.14])
box('forearmR','cap',[-.12,-.29,-.115],[.12,.025,.115])
box('forearmR','skin',[-.14,-.48,-.13],[.14,-.27,.13])
for l in ('legL','legR'):
    box(l,'ink',[-.185,-.61,-.17],[.185,.04,.18])
    box(l,'gold',[-.19,-.82,-.17],[.19,-.58,.32])
    box(l,'ink',[-.20,-.85,-.18],[.20,-.79,.33])
(out/'character.bindings.json').write_text(json.dumps(boxes,indent=2)+'\n')
tris=[[0,2,3],[0,3,1],[4,5,7],[4,7,6],[0,4,6],[0,6,2],[1,3,7],[1,7,5],[0,1,5],[0,5,4],[2,6,7],[2,7,3]]
commands=['pose3d','sample','--in',out/'character.clip.json']
for i in range(16):
    commands.extend(['--time',i/8])
poses=run(*commands)
(out/'poses.json').write_text(json.dumps(poses,indent=2)+'\n')
frames=[]
for i,sample in enumerate(poses['samples']):
    mapping=dict(zip([j['id'] for j in poses['joints']],sample['world']))
    meshes=[]
    for b in boxes:
        m=mapping[b['joint']]
        p=[]
        for corner in itertools.product((0,1),repeat=3):
            src=[b['max' if v else 'min'][j] for j,v in enumerate(corner)]
            p.append([sum(m[4*c+r]*src[c] for c in range(3))+m[12+r] for r in range(3)])
        meshes.append({'vertices':p,'triangles':tris,'material':b['material']})
    spec={'version':1,'size':[112,112],'pixels_per_unit':26,'light':[-.4,.8,.8],
          'materials':materials,'meshes':meshes,'views':[{'id':'wave','yaw':22,'pitch':10}]}
    path=out/f'pose-{i:02}.maquette.json'
    path.write_text(json.dumps(spec,separators=(',',':'))+'\n')
    run('workshop','maquette','--in',path,'--out',out/f'pose-{i:02}')
    frames.append(out/f'pose-{i:02}'/'wave.png')
assert len({f.read_bytes() for f in frames})>=12, 'Rendered projection did not animate'
try:
    from PIL import Image,ImageDraw
except ImportError:
    pass # Native renderer PNG proof is still valid without a GIF encoder.
else:
    gif=[]
    contact=Image.new('RGB',(4*224,224),'#121d30')
    for i,f in enumerate(frames):
        px=Image.open(f).convert('RGBA').resize((224,224),Image.Resampling.NEAREST)
        stage=Image.new('RGB',px.size,'#121d30')
        d=ImageDraw.Draw(stage)
        d.ellipse((76,174,144,192),fill='#192a41')
        stage.paste(px,(0,0),px)
        if i in (0,4,8,12): contact.paste(stage, (224*(i//4),0))
        gif.append(stage)
    gif[0].save(out/'character.gif',save_all=True,append_images=gif[1:],duration=125,loop=0)
    contact.save(out/'contact.png')
print('16 true 3D joint poses projected; geometry was attached rigidly to joints')
