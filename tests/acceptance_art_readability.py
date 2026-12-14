import argparse,json,subprocess,sys,tempfile,zipfile,io
from pathlib import Path
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_readability import review,sha
p=argparse.ArgumentParser();p.add_argument('--evidence',required=True,type=Path);a=p.parse_args()
s=ROOT/'demos/portable/ronda-neon-gerador/art/game/rua.png'
im=Image.open(s).convert('RGBA')
bg=[np.array(im.crop(x)) for x in [(0,0,40,40),(170,125,210,165)]]
asset=np.zeros((40,40,4),np.uint8)
roles=[('eye',4,4),('weapon',12,12),('hazard',21,21),('pickup',30,30)]
config=[]
for k,x,y in roles:
    asset[y:y+2,x:x+2]=[245,247,236,255]
    config.append({'id':k,'role':k,'region':[x,y,2,2]})
r,_=review(asset,bg,config,1.2,2)
assert {u['role'] for u in r[0]}==set(k for k,x,y in roles)
assert all(x['visible_pixels']==4 and x['nearest_other_mark_px']>=2 for v in r for x in v)
n=asset.copy();n[4:6,4:6]=np.median(bg[0][3:7,3:7],axis=(0,1)).astype(np.uint8)
f,_=review(n,bg,config,1.2,2)
assert f[0][0]['status']=='review' and f[0][0]['local_contrast_p25']<r[0][0]['local_contrast_p25']
with tempfile.TemporaryDirectory() as t:
  root=Path(t)
  def save(filename,data):
      p=root/filename;Image.fromarray(data).save(p);return {'path':p.name,'sha256':sha(p.read_bytes())}
  j={'asset':dict(save('markers.png',asset),id='test-scene'),'backgrounds':[save(str(i)+'.png',x) for i,x in enumerate(bg)],
     'targets':config,'minimum_contrast':1.2,'minimum_gap_px':2}
  q=root/'job.json';q.write_text(json.dumps(j));out=root/'proof.zip'
  subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_readability.py'),str(q),str(out)],check=True,capture_output=True)
  with zipfile.ZipFile(out) as z:assert Image.open(io.BytesIO(z.read('preview-native.png'))).size==(80,40)
d={'section':171,'real_imagegen_backgrounds':2,'pixel_zoom':1,'markers':4,'low_contrast_eye_detected':True,
 'input_source_sha256':sha(s.read_bytes()),'normal_eye_contrast':r[0][0]['local_contrast_p25'],'low_contrast_eye':f[0][0]['local_contrast_p25']}
a.evidence.write_text(json.dumps(d,indent=2)+'\n');print(d)
