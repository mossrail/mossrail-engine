import io, json, os, sys, time, shutil, hashlib, subprocess, zipfile
from pathlib import Path
from PIL import Image, ImageChops
root=Path(sys.argv[1]).resolve(); out=Path(__file__).resolve().parent
sys.path.insert(0,str(root/'tools'))
from mossrail_art_ora import pack, unpack
start=time.monotonic(); steps=[]
demo=root/'demos/portable/ronda-neon-gerador'
sources={}
def sha(b):return hashlib.sha256(b).hexdigest()
def dump(path,data):path.write_text(json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n')
def png(img): b=io.BytesIO();img.save(b,format='PNG');return b.getvalue()
def run(argv,output=None):
    t=time.monotonic(); p=subprocess.run(list(map(str,argv)),cwd=root,capture_output=True,timeout=35)
    steps.append({'argv':list(map(str,argv)),'duration_ms':round((time.monotonic()-t)*1000),'returncode':p.returncode})
    if p.returncode: raise RuntimeError(p.stderr.decode(errors='replace')[:1000])
    if output: output.write_bytes(p.stdout)
    return p.stdout
provenance=json.loads((demo/'art/PROVENIENCIA.json').read_bytes())['source_art']
for name,digest in provenance.items(): assert sha((demo/'art/original'/name).read_bytes())==digest
layers=[];docs={};nodes={}
for name,at in [('rua',(0,0)),('viajante',(39,74)),('guardiao',(77,61))]:
    raw=(demo/f'art/game/{name}.png').read_bytes();sources[name]=sha(raw)
    if name=='rua':
        with Image.open(io.BytesIO(raw)) as im:raw=png(im.crop((0,0,128,128)))
    im=Image.open(io.BytesIO(raw)).convert('RGBA')
    layers.append(dict(name=name,x=at[0],y=at[1],png=raw)); docs[name]=dict(type='MossCanvas',w=im.width,h=im.height,rgba=list(im.tobytes()))
    nodes[name]=dict(kind='canvas',source=name)
    if name!='rua': nodes[name+'-at']={'kind':'move','in':name,'x':at[0],'y':at[1]}
nodes['first']=dict(kind='over',bottom='rua',top='viajante-at')
nodes['final']=dict(kind='over',bottom='first',top='guardiao-at')
docs['board']=dict(type='MossGraph',w=128,h=128,nodes=nodes,output='final',spatial='final')
doc=dict(schema='mossrail.creative-core/v1',workspace='hybrid',active='board',documents=docs)
dump(out/'illustration.moss.json',doc)
moss=json.loads(run(['node',root/'tools/creative-studio/cli.cjs',out/'illustration.moss.json'],out/'moss-evaluation.json'))
dump(out/'illustration-reopened.moss.json',json.loads(moss['state']))
again=json.loads(run(['node',root/'tools/creative-studio/cli.cjs',out/'illustration-reopened.moss.json']))
assert moss['rgba']==again['rgba']
ora=pack(128,128,list(reversed(layers))); (out/'illustration.ora').write_bytes(ora)
assert unpack(ora)['layers']==list(reversed(layers))
run([root/'mossrail','--workspace',out,'art-workflow','inspect-ora','--file','illustration.ora'],out/'ora-inspect.json')
with zipfile.ZipFile(io.BytesIO(ora)) as ori: flat=ori.read('mergedimage.png')
(out/'illustration.png').write_bytes(flat)
image=Image.open(io.BytesIO(flat)).convert('RGBA')
assert image.tobytes()==bytes(moss['rgba'])
stage=out/'game';stage.mkdir()
for name in ('sprites','sfx','music'):shutil.copytree(demo/name,stage/name)
for name in ('project.json','input.json'):shutil.copyfile(demo/name,stage/name)
game=json.loads((stage/'project.json').read_bytes())
source=json.loads((stage/'sprites/viajante-gerado.json').read_bytes())
pal=[tuple(bytes.fromhex(c[1:])) for c in game['palette']]
symbols='0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ+/'
assert len(pal)==len(symbols)
seen={}; pix=image.load(); error=0; rows=[]
for y in range(128):
    row=''
    for x in range(128):
        rgb=pix[x,y][:3]
        if rgb not in seen: seen[rgb]=min(range(64),key=lambda n:sum((a-b)**2 for a,b in zip(pal[n],rgb)))
        j=seen[rgb]; row+=symbols[j]; error+=sum((a-b)**2 for a,b in zip(pal[j],rgb))
    rows.append(row)
asset=dict(version=1,id='illustration',kind='sprite',size=[128,128],palette=game['palette'],layers=[{'id':'ink'}],cels={'import:0':rows},
frames=[{'id':'idle','cels':{'ink':'import:0'},'duration':60,'pivot':[0,0],'hitbox':[0,0,1,1],'source_rect':[0,0,128,128]}])
dump(stage/'sprites/illustration.json',asset)
game['sprites']['illustration']='sprites/illustration.json';game['layers'].append({'sprite':'illustration','at':[0,0]})
dump(stage/'scene-with-illustration.json',game)
native=root/'build/engine'
for key,entry in [('control','project.json'),('illustrated','scene-with-illustration.json')]:
    run([native,'--project',stage/entry,'--input',stage/'input.json','--frames','200','--scale','1','--capture','1','--screenshots','200','--out',out/key])
base=json.loads((out/'control/telemetry.json').read_bytes())['frames']
tested=json.loads((out/'illustrated/telemetry.json').read_bytes())['frames']
goal=[r['frame'] for r in tested if any(e['type']=='goal' for e in r['events'])]
a=Image.open(out/'control/frame_00000.png').convert('RGB');b=Image.open(out/'illustrated/frame_00000.png').convert('RGB')
changed=sum(x!=y for x,y in zip(a.getdata(),b.getdata()))
assert len(tested)==200 and goal==[178] and base==tested and changed>0
dump(out/'receipt.json',{'schema':'mossrail.studio-benchmark-illustration/v1','seconds':round(time.monotonic()-start,3),'commands':steps,
'prepared_imagegen_source_sha256':sources,'originals_verified':provenance,'human_interventions':0,'automated_setup_actions':['crop existing street raster 128×128 without resizing','position two existing generated characters','assemble and reopen documents','nearest indexed palette conversion for runtime copy'],
'quality':{'layers':3,'ora_exact_individual_layers':True,'moss_ora_exact_rgba':True,'moss_reopen_exact':True,'native_changed_pixels':changed,'native_frames':len(tested),'gameplay_trace_equal':True,'goal_frames':goal,'indexed_channel_rmse':(error/(128*128*3))**.5},
'failures':[{'stage':'first native variant attempt','reason':'sprite frame required hitbox','resolution':'added inert 1x1 hitbox to background-only sprite','human_intervention':False}],'scope':'Technical non-public acceptance using existing ImageGen art; no new art or human artistic rating.'})
print(out/'receipt.json',changed)
