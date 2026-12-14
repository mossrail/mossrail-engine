import argparse,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_detail import simplify,compare,sha
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
im=np.full((40,40,4),[33,51,77,255],np.uint8)
for x in range(5,35,5):
    for y in range(5,35,5):im[y,x]=[239,222,126,255]
protect=np.zeros((40,40),bool);protect[20,20]=True;sel=np.zeros((40,40),bool);sel[2:38,2:38]=True
out,ops=simplify(im,sel,protect,{})
assert len(ops)>24 and np.array_equal(out[protect],im[protect])
regions=[{'id':'texture','region':[4,4,32,32]}];stats=compare(im,out,regions,.06)[0]
assert stats['after']['edge_density']<stats['before']['edge_density']*.1
assert stats['after']['luma_entropy_bits16']<stats['before']['luma_entropy_bits16']
r=ROOT/'demos/portable/ronda-neon-gerador/art/game/rua.png'
with tempfile.TemporaryDirectory() as t:
    d=Path(t)
    def pimg(k,x):
        p=d/(k+'.png');Image.fromarray(x).save(p);return {'path':p.name,'sha256':sha(p.read_bytes())}
    j={'asset':dict(pimg('sprite',im),id='detail-fixture'),'selection':pimg('selection',np.uint8(sel)*255),
       'protect':pimg('focus',np.uint8(protect)*255),'background':pimg('bg',np.array(Image.open(r).convert('RGBA').crop((0,0,40,40)))),'regions':regions}
    f=d/'job.json';f.write_text(json.dumps(j));out=d/'proof.zip'
    subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_detail.py'),str(f),str(out),'--apply'],check=True)
    with zipfile.ZipFile(out) as z:assert z.read('original.png')==(d/'sprite.png').read_bytes() and z.read('preview-context.png')
e={'section':172,'edge_density_before':stats['before']['edge_density'],'edge_density_after':stats['after']['edge_density'],
   'luma_entropy_before':stats['before']['luma_entropy_bits16'],'luma_entropy_after':stats['after']['luma_entropy_bits16'],
   'hf_measured_both_variants':True,'simplified_pixels':len(ops),'focus_mark_preserved':True}
a.evidence.write_text(json.dumps(e,indent=2)+'\n');print(e)
