import argparse,hashlib,io,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_isolated import proposals
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
image=np.zeros((16,18,4),np.uint8);image[1:14,1:15]=[33,79,141,255]
image[5,5]=[224,23,92,255];image[4,9]=[253,234,169,255];image[8,8]=[120,223,222,255];image[15,16]=[241,72,32,255]
mask=np.zeros(image.shape[:2],np.uint8);mask[4,9]=mask[8,8]=mask[15,16]=255
ops,n=proposals(image,{},mask>0);assert [x['at'] for x in ops]==[[5,5]] and n==3
with tempfile.TemporaryDirectory() as t:
    t=Path(t);src=t/'source.png';m=t/'mask.png'
    Image.fromarray(image).save(src);Image.fromarray(mask).save(m)
    h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    initial=h(src)
    j=t/'job.json';j.write_text(json.dumps({'asset':'hero','expect':initial,'protection':{'path':'mask.png','sha256':h(m)}}))
    def call(action,src,j,out):
        subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_isolated.py'),action,str(src),str(j),str(out)],check=True,capture_output=True)
    z=t/'dry.zip';call('propose',src,j,z)
    with zipfile.ZipFile(z) as z:
        assert 'result.png' not in z.namelist()
        patch=t/'patch.json';patch.write_bytes(z.read('patch.json'))
    out=t/'applied.zip';call('apply',src,patch,out)
    with zipfile.ZipFile(out) as z:
        after=np.asarray(Image.open(io.BytesIO(z.read('result.png'))))
        assert np.array_equal(after[mask>0],image[mask>0]) and not np.array_equal(after,image)
        candidate=t/'candidate.png';candidate.write_bytes(z.read('result.png'))
    u=t/'undo.zip';call('undo',candidate,patch,u)
    with zipfile.ZipFile(u) as z:assert np.array_equal(np.asarray(Image.open(io.BytesIO(z.read('result.png')))),image)
    assert h(src)==initial
r={'section':158,'corrected_pixels':1,'protected_pixels':3,'intentional_examples':['eye','highlight','particle'],
   'dry_run_separate':True,'exact_rgba_undo':True,'source_unmodified':True}
a.evidence.write_text(json.dumps(r,indent=2)+'\n');print(r)
