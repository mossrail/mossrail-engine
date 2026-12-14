import argparse,hashlib,io,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_grid_drift import scan
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
rng=np.random.default_rng(31);palette=np.array([[17,23,41,255],[219,83,56,255],[92,206,154,255],[238,228,186,255]],np.uint8)
base=palette[rng.integers(0,len(palette),(36,36))]
gross=np.repeat(np.repeat(base,4,0),4,1)
clean,ma=scan(gross,4,[0,0],32);assert not ma.any() and sum(d['valid_grid_edges'] for d in clean['axes'])>5000
part=gross.copy();part[40:104,40:104]=np.roll(gross[40:104,40:104],1,axis=1)
result,mask=scan(part,4,[0,0],32)
assert mask.any() and not mask[:40].any() and not mask[104:].any() and not mask[:,:40].any() and not mask[:,105:].any()
assert any(k['phase_changed'] and k['phase']==1 for r in result['regions'] for k in r['observations'] if k['axis']=='x')
other=gross.copy();other[40:104,40:104]=np.repeat(np.repeat(base[:13,:13],5,0),5,1)[:64,:64]
size,altmask=scan(other,4,[0,0],32)
assert any(k['step_changed'] and k['alternative']['step']==5 for r in size['regions'] for k in r['observations'])
roi,r=scan(part,4,[0,0],32,roi=[0,0,32,32]);assert roi['status']=='clear'
with tempfile.TemporaryDirectory() as t:
    d=Path(t);img=d/'fixture.png';Image.fromarray(part).save(img);ref=img.read_bytes()
    j=d/'grid.json';j.write_text(json.dumps({'asset':'grid-test','expect':hashlib.sha256(ref).hexdigest(),'step':4,'origin':[0,0],'window':32}))
    out=d/'evidence.zip'
    subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_grid_drift.py'),str(img),str(j),str(out)],check=True,capture_output=True)
    with zipfile.ZipFile(out) as f:assert np.array_equal(np.asarray(Image.open(io.BytesIO(f.read('violations.png'))))>0,mask)
    assert img.read_bytes()==ref
e={'section':155,'clean_off_grid':0,'valid_fixture_edges':sum(d['valid_grid_edges'] for d in clean['axes']),
   'phase_shift_px':1,'phase_violation_pixels':int(mask.sum()),'size_change':[4,5],'size_violation_pixels':int(altmask.sum()),
   'detected_regions':len(result['regions']),'scope':'strong RGBA edges; phase windows are diagnostics'}
a.evidence.write_text(json.dumps(e,indent=2)+'\n');print(e)
