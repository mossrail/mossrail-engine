import argparse,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_lighting import inspect,sha
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
im=np.ones((20,32,4),np.uint8)*255
im[:,:8,:3]=[196,183,159];im[:,8:16,:3]=[68,59,54];im[:,16:24,:3]=[244,223,57];im[:,24:,:3]=[192,192,192]
d={'light':{'direction':[1,0,0],'reference_kelvin':6000,'luminance_range':[.2,.8],'white_reference_bias':0.,'white_bias_tolerance':.12},
    'regions':[{'id':'lit','kind':'surface','box':[0,0,8,20],'normal':[1,0,0]},
      {'id':'shade','kind':'surface','box':[8,0,8,20],'normal':[-1,0,0]},
      {'id':'spark','kind':'emissive','box':[16,0,8,20]},
      {'id':'white','kind':'white_reference','box':[24,0,8,20]}],
    'pairs':[{'lit':'lit','shade':'shade'},{'lit':'lit','shade':'spark'}]}
ok=inspect(im,d);assert ok['status']=='consistent' and ok['exempt']==['spark']
bad=im.copy();bad[:,:8]=im[:,8:16];bad[:,8:16]=im[:,:8];bad[:,24:,:3]=[100,146,225]
rr=inspect(bad,d); assert {'inverted','intensity','warm_cool_bias'}=={q['kind'] for q in rr['violations']}
with tempfile.TemporaryDirectory() as t:
    root=Path(t);src=root/'bad.png';Image.fromarray(bad).save(src)
    j=root/'job.json';j.write_text(json.dumps(dict(d,asset='test',expect=sha(src.read_bytes()))))
    out=root/'report.zip';subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_lighting.py'),str(src),str(j),str(out)],check=True,capture_output=True)
    with zipfile.ZipFile(out) as z:assert json.loads(z.read('report.json'))['violations']==rr['violations']
res={'section':167,'expected_direction_passed':True,'inversion_detected':True,'intensity_and_warm_cool_detected':True,'emissive_exempt':True}
a.evidence.write_text(json.dumps(res,indent=2)+'\n');print(res)
