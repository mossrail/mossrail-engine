import argparse,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_material_consistency import *
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
thresholds={k:.08 for k in FEATURES};thresholds.update(edge_l1=.035,chroma_median=.035,lit_delta=.032)
observations={}
for k,i in enumerate(sorted(MATERIALS)):
    rgb=np.array([60+k*11,74+k*11,98+k*11]);im=np.full((48,64,4),255,np.uint8)
    vals=np.arange(16)
    texture=np.stack([np.tile((vals%4)*4,(24,1))]*3,-1)
    texture=texture.repeat(2,axis=1);patch=np.clip(rgb+texture+np.where(np.indices((24,32))[0][:,:,None]<12,25,-20),0,255)
    im[8:32,5:37,:3]=patch
    clip=im.copy();clip[12:36,23:55,:3]=patch
    wrong=clip.copy();wrong[12:36,23:55,:3]=np.flip(patch,axis=0)*0.55
    a0={'box':[5,8,32,24],'lit':[5,8,32,8],'shadow':[5,25,32,7]}
    a1={'box':[23,12,32,24],'lit':[23,12,32,8],'shadow':[23,29,32,7]}
    expected=signature(im,a0);same=signature(clip,a1);bad=signature(wrong,a1)
    assert compare(expected,same,i,thresholds)['status']=='consistent-with-profile'
    bad=compare(expected,bad,i,thresholds);assert bad['status']=='flagged' and 'lit_delta' in bad['violations']
    observations[i]={'same_material_moved_exact':expected==same,'flagged_features':bad['violations']}
with tempfile.TemporaryDirectory() as d:
    d=Path(d);r=[]
    for i,(data,q) in enumerate(((im,a0),(clip,a1),(wrong,a1))):
        f=d/(str(i)+'.png');Image.fromarray(data).save(f);r.append(dict(q,id=str(i),path=f.name,sha256=sha(f.read_bytes())))
    j=d/'input.json';j.write_text(json.dumps({'material':'wood','thresholds':thresholds,'observations':r}))
    out=d/'result.zip';subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_material_consistency.py'),str(j),str(out)],check=True,capture_output=True)
    with zipfile.ZipFile(out) as z:assert json.loads(z.read('report.json'))['comparisons'][1]['status']=='flagged'
e={'section':164,'declared_material_profiles':observations,'scope':'controlled equivalents, label-driven; not semantic image classification'}
a.evidence.write_text(json.dumps(e,indent=2)+'\n');print(e)
