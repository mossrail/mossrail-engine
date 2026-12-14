import argparse,json,subprocess,sys,tempfile,zipfile,io
from pathlib import Path
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_ramps import *
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
def entry(id,rgba,locked=False):return dict(id=id,material='leaf',role='fill',rgba=rgba,locked=locked)
pal={'id':'forest','version':1,'entries':[entry('shade','173243ff',True),entry('near-shade','183344ff'),
       entry('body','188754ff'),entry('rimglow','ffecc0ff')]}
r=[{'id':'leaf-ramp','material':'leaf','slots':['shade','near-shade','body','rimglow'],'redundant_below':.02}]
b=analyze(pal,r)['leaf-ramp'];assert b['redundant_steps']==[0]
bad=[dict(r[0],slots=list(reversed(r[0]['slots'])))]
assert analyze(pal,bad)['leaf-ramp']['out_of_order_steps']==[0,1,2]
edit={'ramp':'leaf-ramp','slots':['shade','body','rimglow'],'degrees':80,'min_endpoint_contrast':5}
new,d=remap(pal,r,edit)
assert new['version']==2 and d['protected_slots']==['shade'] and len(d['updated'])==2
assert d['analyses_after']['leaf-ramp']['out_of_order_steps']==[] and d['analyses_after']['leaf-ramp']['endpoint_luminance_contrast']>=5
try:remap(pal,r,dict(edit,min_endpoint_contrast=20))
except ValueError:pass
else:raise AssertionError('broken contrast accepted')
with tempfile.TemporaryDirectory() as t:
    t=Path(t);pr=t/'palette.json';pr.write_bytes(canonical(pal))
    im=np.tile(np.array([rgba('188754ff'),rgba('188754ff'),rgba('173243ff')],np.uint8),(2,1,1))
    src=t/'sprite.png';Image.fromarray(im).save(src);raw=src.read_bytes();j=t/'req.json';j.write_text(json.dumps({
       'asset':'actor','expect':sha(canonical(pal)),'ramps':r,'edit':edit,'region':[0,0,1,2],'source_sha256':sha(raw)}))
    out=t/'out.zip';subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_ramps.py'),str(pr),str(j),str(out),'--source',str(src),'--apply'],check=True,capture_output=True)
    with zipfile.ZipFile(out) as z:
      m=np.asarray(Image.open(io.BytesIO(z.read('result.png'))));assert np.array_equal(m[:,1:],im[:,1:]) and np.any(m[:,0]!=im[:,0])
      assert z.read('original-raster.png')==raw
e={'section':163,'redundant_steps':[0],'out_of_order_detected':3,'locked_slot_preserved':True,'remapped_material_pixels':2,
   'endpoint_contrast_after':d['analyses_after']['leaf-ramp']['endpoint_luminance_contrast'],'excess_contrast_floor_refused':True}
a.evidence.write_text(json.dumps(e,indent=2)+'\n');print(e)
