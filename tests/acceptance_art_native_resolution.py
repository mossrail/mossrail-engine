import argparse,hashlib,io,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_native_resolution import normalize
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
rng=np.random.default_rng(991);palette=np.array([[18,16,80,255],[43,174,72,255],[228,185,34,255],[241,120,87,255],[0,0,0,0]],dtype=np.uint8)
native=palette[rng.integers(0,5,(17,20))]
large=np.repeat(np.repeat(native,4,0),4,1)
framed=np.zeros((72,85,4),np.uint8);framed[2:70,3:83]=large
job={'size':[20,17],'origin':[3,2],'step':4,'pivot_source':[43,66],'pixels_per_unit':8,'preview_scale':6,'asset':'hero'}
m,x,y=normalize(framed,job)
assert m['native_pivot']==[10,16] and m['world_size']==[2.5,2.125] and np.array_equal(x,native)
assert np.array_equal(y,np.repeat(np.repeat(native,6,0),6,1))
dirty=large.copy();dirty[1::4,1::4,0]^=6
m,b,_=normalize(dirty,dict(job,origin=[0,0],pivot_source=[40,64]));assert m['method']=='reconstructed_rgba_median' and np.array_equal(b,native)
try:normalize(framed,dict(job,pivot_source=[44,66]))
except ValueError:pass
else:raise AssertionError('misaligned pivot')
with tempfile.TemporaryDirectory() as t:
    d=Path(t);src=d/'source.png';Image.fromarray(framed).save(src);raw=src.read_bytes()
    j=d/'job.json';j.write_text(json.dumps(dict(job,expect=hashlib.sha256(raw).hexdigest())))
    out=d/'export.zip';subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_native_resolution.py'),str(src),str(j),str(out),'--apply'],check=True,capture_output=True)
    with zipfile.ZipFile(out) as z:
        assert z.read('original')==raw and np.array_equal(np.asarray(Image.open(io.BytesIO(z.read('native.png')))),native)
        assert json.loads(z.read('workbench.json'))['documents']['native']['rgba']==native.ravel().tolist()
    assert src.read_bytes()==raw
d={'section':156,'native_size':[20,17],'native_pivot':[10,16],'world_size':[2.5,2.125],'nearest_preview_scale':6,
   'exact_pixel_and_reconstructed_control':True,'off_grid_pivot_rejected':True,'original_revision_preserved':True}
a.evidence.write_text(json.dumps(d,indent=2)+'\n');print(d)
