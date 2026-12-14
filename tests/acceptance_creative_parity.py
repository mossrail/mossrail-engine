import argparse,json,os,subprocess,sys,tempfile,time
from pathlib import Path
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_creative_document import Store,ingest,emit,enc_png,png
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True)
for k in ('pixelorama','krita','aseprite'):p.add_argument('--'+k,type=Path)
a=p.parse_args(); rows={}
with tempfile.TemporaryDirectory() as td:
    w=Path(td);s=Store(w/'store');env={**os.environ,'HOME':str(w),'QT_QPA_PLATFORM':'xcb' if os.environ.get('DISPLAY') else 'offscreen','SDL_VIDEODRIVER':'dummy'}
    for k in ('DATA','CONFIG','CACHE'):(w/k).mkdir();env['XDG_'+k+'_HOME']=str(w/k)
    source=ROOT/'demos/portable/ronda-neon-gerador/art/game/viajante.png';b=s.put(source.read_bytes())
    def cmd(args,timeout=20):
        start=time.perf_counter()
        try:
            q=subprocess.run([str(y) for y in args],env=env,cwd=w,capture_output=True,text=True,timeout=timeout)
            return q.returncode,q.stdout+q.stderr,round((time.perf_counter()-start)*1000,1)
        except subprocess.TimeoutExpired as e:
            b=(e.stdout or b'')+(e.stderr or b'')
            return 124,b.decode(errors='replace') if isinstance(b,bytes) else b,timeout*1000
    def pixels(x):
        with Image.open(x) as im:return np.array(im.convert('RGBA'))
    model={'positions':[[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]],'uv':[[0.,0.],[1.,0.],[0.,1.]],'triangles':[[0,1,2]]}
    g=w/'reference.gltf';g.write_bytes(emit('gltf',model,s))
    code="""import bpy,json
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=%r)
d=next(o.data for o in bpy.context.scene.objects if o.type=='MESH')
print('MOSS-GLTF:'+json.dumps([len(d.vertices),len(d.polygons),len(d.uv_layers.active.data)]))
"""%str(g)
    rc,out,ms=cmd(['/usr/bin/blender','-b','--factory-startup','--disable-autoexec','-t','1','--python-expr',code])
    assert rc==0 and 'MOSS-GLTF:[3, 1, 3]' in out,out
    version=next(x for x in out.splitlines() if x.startswith('Blender '))
    assert ingest('gltf',g.read_bytes(),s)==model
    rows['Blender']={'reference_version':version,'status':'validated','operation':'triangle+UV import','time_ms':ms,'geometry':[3,1,3]}
    if a.pixelorama:
        v=w/'pixel.png';rc,out,ms=cmd([a.pixelorama,'--headless','--','--pixelorama-version','--export','--output',v,source],8)
        match=v.is_file() and np.array_equal(pixels(v),pixels(source))
        rows['Pixelorama']={'reference_version':'1.2.4','binary_release_sha256':'692473e44fe90ea02de49048343d6b3cb86749b7beb166286dbc3a308c568e0b',
             'status':'validated' if match else 'partial','operation':'CLI PNG import/re-export','time_ms':ms,'exact_rgba':bool(match),'process_exit':rc}
    else:rows['Pixelorama']={'reference_version':'1.2.4','status':'partial','operation':'CLI PNG import/re-export','executed':False}
    sprite={'size':[14,30],'layers':[{'name':'Ronda','visible':True,'opacity':255}],
        'frames':[{'ms':80,'cels':{'0':{'at':[0,0],'opacity':255,'png':b}}},{'ms':120,'cels':{'0':{'at':[0,0],'opacity':255,'link':0}}}]}
    exchange=w/'ronda.aseprite';exchange.write_bytes(emit('ase',sprite,s))
    read=ingest('ase',exchange.read_bytes(),s)
    assert read['size']==sprite['size'] and read['frames'][1]==sprite['frames'][1]
    cel=read['frames'][0]['cels']['0']['png'];assert png(s.blob(cel)).tobytes()==Image.open(source).convert('RGBA').tobytes()
    ase={'reference_version':'1.3.18.6 trial','status':'partial','operation':'read RGBA+linked frame; no trial save',
         'native_codec_roundtrip':True,'verified_external':False}
    if a.aseprite:
        lua=w/'probe.lua';lua.write_text('local s=app.activeSprite\nif s then print("MOSS-ASE:"..s.width..":"..s.height..":"..#s.frames..":"..#s.layers..":"..s.frames[2].duration) end\n')
        rc,out,ms=cmd([a.aseprite,'-b','--list-layers',exchange])
        ase.update(operation='read layer name from linked-cel ASE file; no trial save',time_ms=ms,verified_external=any(x.strip()=='Ronda' or x.strip().endswith('full-version.Ronda') for x in out.splitlines()),process_exit=rc,diagnostic=out.strip()[-220:])
        if ase['verified_external']:ase['status']='validated'
    rows['Aseprite']=ase
    ora={'size':[14,30],'layers':[{'name':'Viajante','blob':b,'offset':[0,0],'opacity':1,'visible':True}]}
    x=w/'ronda.ora';x.write_bytes(emit('ora',ora,s));assert ingest('ora',x.read_bytes(),s)==ora
    k={'reference_version':'5.3.4.1','status':'partial','operation':'OpenRaster import to PNG','executed':False}
    if a.krita:
        _,version_text,_=cmd([a.krita,'--version'])
        k['reference_version']=next((line.strip() for line in version_text.splitlines() if line.lower().startswith('krita ')),k['reference_version'])
        output=w/'krita.png';rc,out,ms=cmd([a.krita,'--export','--export-filename',output,x])
        match=output.is_file() and np.array_equal(pixels(output),pixels(source))
        k.update(executed=True,status='validated' if match else 'partial',exact_rgba=bool(match),time_ms=ms,process_exit=rc,diagnostic=out.strip()[-220:])
    rows['Krita']=k
r={'section':151,'compared':rows,'native_gap_closed':'ASE RGBA flat image and linked cels',
   'matrix_version':'151.2','externally_validated':sum(q['status']=='validated' for q in rows.values())}
a.evidence.write_text(json.dumps(r,indent=2)+'\n');print(r)
