import argparse,hashlib,io,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_dither import dither,metrics
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
im=np.full((24,32,4),128,np.uint8);im[:,:,3]=255;ids=np.ones(im.shape[:2],np.uint8)
palette={'1':[[0,0,0],[255,255,255]],'2':[[30,55,106],[192,219,242]]}
A,s=dither(im,ids,palette,[0,0,32,24],'bayer')
assert np.array_equal(A[:4,:4],A[4:8,4:8]) and np.count_nonzero(A[:4,:4,0])==8
mb=metrics(A,s);assert mb['period_candidates'] and mb['two_color_minority_fraction']==.5
ids[:,16:]=2;ids[:,0]=0;im[0,0]=0
B,active=dither(im,ids,palette,[0,0,32,24],'diffusion')
copy=im.copy();copy[:,:16,:3]=243
C,_=dither(copy,ids,palette,[0,0,32,24],'diffusion')
assert np.array_equal(B[:,16:],C[:,16:]) and np.array_equal(B[:,0],im[:,0])
assert {tuple(x) for x in B[:,16:,:3].reshape(-1,3)}==set(map(tuple,palette['2']))
with tempfile.TemporaryDirectory() as t:
    t=Path(t);src=t/'r.png';mat=t/'m.png';Image.fromarray(im).save(src);Image.fromarray(ids).save(mat)
    digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    j=t/'job.json';j.write_text(json.dumps({'asset':'scene','expect':digest(src),'method':'diffusion',
      'materials':{'path':mat.name,'sha256':digest(mat)},'palettes':palette}))
    out=t/'result.zip';subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_dither.py'),str(src),str(j),str(out),'--apply'],check=True,capture_output=True)
    with zipfile.ZipFile(out) as z:
        assert z.read('original.png')==src.read_bytes() and np.array_equal(np.asarray(Image.open(io.BytesIO(z.read('result.png')))),B)
r={'section':160,'pattern_half_density_4x4':True,'period_candidates':mb['period_candidates'],'materials_tested':2,
    'neighbor_material_independent':True,'inactive_and_original_intact':True}
a.evidence.write_text(json.dumps(r,indent=2)+'\n');print(r)
