import argparse,json,sys,tempfile,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_deformation import run
from mossrail_art_grid import sha
from mossrail_art_palette_registry import canonical
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
profile={'species':'figure','version':1,'landmarks':['hip','shoulder','elbow','hand','other','otherhand'],'basis':'trunk','bones':[{'id':k,'a':x,'b':y,'ratio':z} for k,x,y,z in [('trunk','hip','shoulder',[1,1]),('first','elbow','hand',[.4,1.5]),('second','other','otherhand',[.4,2])]],'angles':[{'id':'angle','a':'shoulder','joint':'elbow','b':'hand','degrees':[55,175]}]}
obs=[{'id':k,'at':v} for k,v in zip(profile['landmarks'],[[10,18],[10,10],[4,13],[20,13],[12,8],[12,19]])]
obs.append({'id':'extra-hand','at':[17,9]})
im=np.zeros((24,24,4),np.uint8);im[4:20,4:20]=[95,100,123,255];im[:,11:13]=0
with tempfile.TemporaryDirectory() as t:
    root=Path(t);pic=root/'fixture.png';Image.fromarray(im).save(pic);rev=sha(pic.read_bytes())
    d={'asset':'deform-fixture','author':'artist','reference':{'path':pic.name,'sha256':rev},'profile':profile,'profile_revision':sha(canonical(profile)),'observations':obs,
      'continuity':[{'id':'torso-edge','box':[4,4,16,16],'a':[9,9],'b':[15,9]}],
      'disallowed_crossings':[{'id':'arms','first':'first','second':'second'}]}
    j=root/'job.json';j.write_text(json.dumps(d));r=run(j,root/'bad.zip')
    kinds={v['kind'] for v in r['findings']};assert {'contour-disconnected','unexpected','proportion','intersection','angle_limit'}<=kinds,kinds
    d['exceptions']=[{'kind':'intersection','id':'arms','reviewer':'director','reason':'Intentional projected overlap on the contact pose','revision':rev}]
    j.write_text(json.dumps(d));o=root/'review.zip';r2=run(j,o)
    with zipfile.ZipFile(o) as z:assert set(z.namelist())=={'report.json','preview.png','suspect.png'}
    assert r2['unresolved']==r['unresolved']-1 and sha(pic.read_bytes())==rev
    d['exceptions'][0]['reviewer']='artist';j.write_text(json.dumps(d))
    try:run(j,root/'invalid.zip');raise AssertionError('self review accepted')
    except ValueError as e:assert 'independent' in str(e)
a.evidence.write_text(json.dumps({'section':180,'detected':sorted(kinds),'flagged_before_exception':r['unresolved'],'unresolved_after':r2['unresolved'],'self_review_rejected':True},indent=2)+'\n')
