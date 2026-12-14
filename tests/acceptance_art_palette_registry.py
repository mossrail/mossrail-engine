import argparse,copy,hashlib,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_palette_registry import registry,revise,adjust,canonical,sha
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
pal={'id':'forest','version':1,'entries':[
 {'id':'eye','role':'face','material':'global','rgba':'facb63ff','locked':True},
 {'id':'leaf','role':'body','material':'plant','rgba':'529663ff','locked':False},
 {'id':'contour','role':'border','material':'plant','rgba':'133a24ff','locked':False,'weight':2},
 {'id':'empty','role':'background','material':'global','rgba':'00000000','locked':False}]}
v=copy.deepcopy(pal);v['version']=2;v['entries'][1]['rgba']='569665ff'
assert revise(pal,v,sha(canonical(pal)))==v
v['entries'][0]['rgba']='000011ff'
try:revise(pal,v,sha(canonical(pal)))
except ValueError:pass
else:raise AssertionError('locked color modified')
im=np.array([[[250,203,99,255],[90,159,112,255],[220,22,44,255],[90,159,112,255],[0,0,0,0]]]*2,np.uint8)
q={'material':'plant','exceptions':[{'region':[2,0,1,2],'rgba':'dc162cff','reason':'warning icons, approved'}],
 'semantic_regions':[{'region':[3,0,1,2],'source':'5a9f70ff','slot':'contour'}]}
out,r=adjust(im,pal,q)
assert np.array_equal(out[:,0],im[:,0]) and np.array_equal(out[:,2],im[:,2]) and r['locked_pixels_unchanged']==2
assert r['real_rgba_count']==4 and r['semantic_edits']==2 and out[0,1].tolist()==[82,150,99,255] and out[0,3].tolist()==[19,58,36,255]
assert sum(o['pixels'] for o in r['outside_palette'])==6 and sum(o['excepted'] for o in r['outside_palette'])==2
with tempfile.TemporaryDirectory() as temp:
    d=Path(temp);p=d/'palette.json';p.write_bytes(canonical(pal));src=d/'src.png'; Image.fromarray(im).save(src); raw=src.read_bytes()
    j=d/'job.json';j.write_text(json.dumps(dict(q,asset='sprite',expect=sha(raw),registry_expect=sha(p.read_bytes()))))
    output=d/'out.zip'
    subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_palette_registry.py'),'quantize',str(p),str(j),str(output),'--source',str(src)],check=True,capture_output=True)
    with zipfile.ZipFile(output) as z:assert z.read('source.png')==raw and json.loads(z.read('report.json'))['version']==1
    assert src.read_bytes()==raw
res={'section':162,'real_rgba_count':4,'locked_pixels_preserved':2,'semantic_assignment_pixels':2,'scoped_exception_pixels':2,
     'outside_palette_pixels':6,'locked_revision_change_refused':True}
a.evidence.write_text(json.dumps(res,indent=2)+'\n');print(res)
