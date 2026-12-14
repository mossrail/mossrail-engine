import argparse,json,shutil,subprocess,sys,tempfile
from pathlib import Path
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_creative_api import SDK
from mossrail_creative_document import enc_png
from mossrail_creative_game_link import sync
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
project=ROOT/'demos/portable/ronda-neon-gerador';eng=ROOT/'build/engine'
with tempfile.TemporaryDirectory() as t:
    w=Path(t);api=SDK(w/'studio')
    raw={}
    for id_ in ('viajante','guardiao'):
        im=Image.open(project/'art/game'/f'{id_}.png').convert('RGBA')
        raw[id_]={'blob':api.store.put(enc_png(im)),'format':'png','metadata':{'size':list(im.size),'name':id_,'opacity':1,'visible':True}}
    _,doc=api.revision();doc['sections']['layers']=raw;A=api.store.save(doc,None)
    prefs={'profile':'mobile','bindings':{'wanderer':{'layer':'viajante'},'keeper':{'layer':'guardiao'}}}
    runtime=w/'runtime';a0=sync(api.store.root,project,runtime,prefs)
    assert a0['rebuilt']==['keeper','wanderer'] and sync(api.store.root,project,runtime,prefs)['rebuilt']==[]
    old=w/'prior';shutil.copytree(runtime,old)
    update=api.transaction({'expect':A,'operations':[{'op':'region','id':'viajante','box':[5,10,5,8],'rgba':[242,16,226,255]}]})
    a1=sync(api.store.root,project,runtime,prefs)
    assert a1['rebuilt']==['wanderer'] and a1['assets']['keeper']['key']==a0['assets']['keeper']['key']
    assert a0['assets']['wanderer']['collision']==a1['assets']['wanderer']['collision']
    assert a1['assets']['wanderer']['lod_downsample']==2 and not (runtime/'art').exists()
    def cli(d,out,frames,*tail,input=None,fail=None):
        cmd=[eng,'--project',d,'--frames',str(frames),'--out',out]
        if input is not None:cmd+=['--input',input]
        cmd+=tail
        q=subprocess.run(list(map(str,cmd)),capture_output=True,text=True)
        if fail:assert q.returncode!=0 and fail in q.stderr,q.stderr
        else:assert q.returncode==0,q.stderr
        return out
    base=cli(old,w/'baseline',16,'--scale',1,'--screenshots',1)
    hot=cli(old,w/'hot',16,'--scale',1,'--screenshots',1,'--reload-sprites',runtime,'--reload-at',8)
    before=np.asarray(Image.open(base/'frame_00007.png').convert('RGBA'))
    first=np.asarray(Image.open(hot/'frame_00007.png').convert('RGBA'))
    diff=np.count_nonzero(np.any(np.asarray(Image.open(base/'frame_00008.png').convert('RGBA'))!=np.asarray(Image.open(hot/'frame_00008.png').convert('RGBA')),axis=2))
    assert np.array_equal(before,first) and diff>=15
    def frames(x):return json.loads((x/'telemetry.json').read_text())['frames']
    assert frames(base)==frames(hot)
    save=w/'checkpoint';cli(old,w/'start',8,'--headless',1,'--save-root',save,'--save-slot','game')
    restored=cli(runtime,w/'resume',8,'--headless',1,'--save-root',save,'--save-slot','game','--resume',1)
    restore=json.loads((restored/'telemetry.json').read_text())
    assert restore['restored_from']=='primary' and restore['start_frame']==8 and restore['frames']==frames(hot)[8:]
    j=runtime/'project.json';doc=json.loads(j.read_text());doc['goal']=[52,120];j.write_text(json.dumps(doc))
    cli(old,w/'bad',2,'--headless',1,'--reload-sprites',runtime,'--reload-at',1,fail='MR_ART_RELOAD')
    e={'section':149,'rebuilt_ids':a1['rebuilt'],'reload_tick':8,'changed_screen_pixels':int(diff),
        'gameplay_telemetry_equal':True,'save_restored_at':restore['start_frame'],'collision_and_ids_stable':True,
        'binary_shader_not_reloaded':True}
a.evidence.write_text(json.dumps(e,indent=2)+'\n');print(e)
