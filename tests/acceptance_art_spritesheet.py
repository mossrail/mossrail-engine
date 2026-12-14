import argparse,io,json,sys,tempfile,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_grid import sha
from mossrail_art_spritesheet import run,playback,render
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
d={'asset':'sheet-fixture','cell':[10,10],'origin':[2,4],'grid':[3,1],'spacing':[2,0],'padding':1,'expected_count':3,
 'excluded':[{'box':[10,0,8,3],'kind':'label'}],
 'frames':[{'id':x,'cell':[i,0],'pivot':[4,7]} for i,x in enumerate(('left','right','hit'))],
 'clips':[{'id':'walk','loop':True,'sequence':[{'frame':'right','ms':75,'events':[{'id':'plant','ms':30}]},{'frame':'left','ms':55}]},
 {'id':'attack','loop':False,'sequence':[{'frame':'left','ms':80},{'frame':'hit','ms':100,'events':[{'id':'impact','ms':9}]}]}]}
im=np.zeros((16,38,4),np.uint8)
im[0:2,12:16]=[210,210,210,255]
for i in range(3):
    x=2+12*i;im[7:11,x+3:x+7]=[70+50*i,80,95,255]
with tempfile.TemporaryDirectory() as t:
    root=Path(t);pic=root/'sheet.png';Image.fromarray(im).save(pic);d['source']={'path':pic.name,'sha256':sha(pic.read_bytes())}
    j=root/'job.json';j.write_text(json.dumps(d));o=root/'review.zip';m=run(j,o)
    with zipfile.ZipFile(o) as z:
        for f in m['frames'].values():
            x,y,w,h=f['source_rect'];raw=z.read(f['path'])
            assert sha(raw)==f['sha256'] and np.array_equal(np.asarray(Image.open(io.BytesIO(raw))),im[y:y+h,x:x+w])
    assert [playback(m,'walk',ms)['frame'] for ms in [0,74,75,129,130]]==['right','right','left','left','right']
    assert [playback(m,'attack',ms)['frame'] for ms in [0,79,80,179,180,1000]]==['left','left','hit','hit','hit','hit']
    assert m['clips']['attack']['frames'][1]['events']==[{'id':'impact','at_ms':89}]
    bad=im.copy();bad[8,12]=[255]*4
    try:render(bad,d);raise AssertionError('bleeding passed')
    except ValueError as e:assert 'bleeding' in str(e)
    for k,v,s in [('expected_count',4,'count'),('origin',[10,4],'clipped')]:
        try:render(im,{**d,k:v});raise AssertionError('invalid sheet accepted')
        except ValueError as e:assert s in str(e)
a.evidence.write_text(json.dumps({'section':181,'clips':m['clips'],'exact_crops':3,'label_excluded':True,'rejected':['bleeding','clipped grid','frame count mismatch']},indent=2)+'\n')
