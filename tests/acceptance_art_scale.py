import argparse,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_scale import record,comp,sha
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
spec=[('door',20,40,16,2.5),('avatar',24,60,32,1.875),('enemy',44,62,24,62/24),('crate',12,14,16,.875)]
with tempfile.TemporaryDirectory() as t:
    d=Path(t);items=[];results=[]
    for k,w,h,ppu,ref in spec:
        m=np.ones((h,w,4),dtype=np.uint8)*255
        p=d/(k+'.png');Image.fromarray(m).save(p)
        q={'id':k,'role':k,'path':p.name,'sha256':sha(p.read_bytes()),'pixels_per_unit':ppu,'pivot':[w/2,h],'reference_height':ref}
        items.append(q);results.append(record(m,q))
    by={r['id']:r for r in results}
    rules=[{'clearance':'door','subject':'avatar','margin_world':.1},{'clearance':'door','subject':'enemy','margin_world':.1}]
    out=comp(rules,by);assert out[0]['fits'] and not out[1]['fits']
    bad=record(np.ones((60,24,4),np.uint8)*255,dict(items[1],pixels_per_unit=16))
    assert bad['status']=='review' and abs(bad['height_deviation_world']-1.875)<1e-9
    j=d/'job.json';j.write_text(json.dumps({'assets':items,'clearances':rules}))
    f=d/'result.zip';subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_scale.py'),str(j),str(f)],check=True,capture_output=True)
    with zipfile.ZipFile(f) as z:assert json.loads(z.read('report.json'))['clearances']==out and z.read('preview.png')
e={'section':165,'shared_world_scale_objects':4,'avatar_clearance_passed':True,'enemy_clearance_refused':True,
    'double_height_ppu_error_detected':True,'world_height_error':bad['height_deviation_world']}
a.evidence.write_text(json.dumps(e,indent=2)+'\n');print(e)
