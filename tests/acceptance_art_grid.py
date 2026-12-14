import argparse,hashlib,io,json,subprocess,sys,tempfile
from pathlib import Path
from zipfile import ZipFile
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_grid import analyze
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);q=p.parse_args()
rng=np.random.default_rng(781)
palette=np.array([[28,71,98,255],[205,91,76,255],[223,213,181,255],[245,210,53,255],[0,0,0,0]],dtype=np.uint8)
master=palette[rng.integers(0,5,(16,18))]
def scaled(p):return np.repeat(np.repeat(master,p,0),p,1)
for p in (3,5,7):
    m,x,_=analyze(scaled(p));assert m['status']=='candidate' and np.array_equal(x,master),m
# Crop begins within a cell, so only complete source cells may be published.
m,x,_=analyze(scaled(5)[2:,3:]);assert m['crop'][:2]==[2,3] and np.array_equal(x,master[1:,1:]),m
noisy=scaled(5);adj=rng.integers(-9,10,noisy[:,:,:3].shape)
noisy[:,:,:3]=np.clip(noisy[:,:,:3].astype(int)+adj,0,255)
m,x,_=analyze(noisy);assert m['axes'][0]['step']==5 and m['axes'][1]['step']==5,m
assert np.quantile(np.abs(x[:,:,:3].astype(int)-master[:,:,:3]),.95)<=6
f=io.BytesIO();Image.fromarray(scaled(7)[:,:,:3]).save(f,format='JPEG',quality=90,subsampling=0);f.seek(0)
m,x,_=analyze(np.asarray(Image.open(f).convert('RGBA')));assert m['status']=='candidate' and m['axes'][0]['step']==7,m
amb=np.full((60,60,4),177,dtype=np.uint8)
assert analyze(amb)[0]['status']=='review'
a=np.repeat(np.repeat(master,5,0),7,1)
assert analyze(a)[0]['status']=='review'
with tempfile.TemporaryDirectory() as t:
    t=Path(t);src=t/'a.png';out=t/'patch.zip';Image.fromarray(scaled(5)).save(src)
    original=src.read_bytes();h=hashlib.sha256(original).hexdigest()
    cmd=[sys.executable,str(ROOT/'tools/mossrail_art_grid.py'),str(src),'--asset','courier','--expect',h,'--output',str(out),'--apply']
    subprocess.run(cmd,check=True,capture_output=True)
    with ZipFile(out) as z:
        assert z.read('original')==original and np.array_equal(np.asarray(Image.open(io.BytesIO(z.read('native.png')))),master)
        doc=t/'workbench.json';doc.write_bytes(z.read('workbench.json'))
        check="const {Studio}=require(process.argv[1]);let s=new Studio(JSON.parse(require('fs').readFileSync(process.argv[2])));console.log(JSON.stringify(Array.from(s.evaluate().rgba)))"
        row=subprocess.check_output(['node','-e',check,str(ROOT/'tools/creative-studio/core.js'),str(doc)])
        assert json.loads(row)==master.ravel().tolist()
        assert json.loads(z.read('report.json'))['source_sha256']==h
    assert src.read_bytes()==original
    assert subprocess.run(cmd,capture_output=True).returncode!=0
    cmd[cmd.index(h)]='0'*64;assert subprocess.run(cmd,capture_output=True).returncode!=0
report={'section':154,'native_dimensions':[18,16],'scales_exact':[3,5,7],'crop_origin':[2,3],
        'jpeg_quality90_grid_recovered':7,'ambiguous_cases_refused':2,'native_rgba_exact':True,'workbench_core_rgba_exact':True,'original_preserved_and_stale_revision_refused':True}
q.evidence.write_text(json.dumps(report,indent=2)+'\n');print(report)
