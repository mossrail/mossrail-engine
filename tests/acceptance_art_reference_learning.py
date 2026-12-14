import argparse,copy,json,sys,tempfile,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_grid import sha
from mossrail_art_palette_registry import canonical
from mossrail_art_reference_learning import run
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
with tempfile.TemporaryDirectory() as t:
    root=Path(t)
    def pin(k,im):
        f=root/(k+'.png');Image.fromarray(im).save(f);return {'id':k,'path':f.name,'sha256':sha(f.read_bytes()),'role':'actor'}
    def fixture(yx,col):
        im=np.zeros((20,20,4),np.uint8);y,x,h,w=yx;im[y:y+h,x:x+w]=col;return im
    refs=[pin('alpha',fixture([5,5,10,10],[100,120,145,255])),pin('beta',fixture([3,4,12,11],[115,125,148,255]))]
    candidate=pin('different',fixture([4,4,11,11],[125,120,150,255]))
    broken=pin('narrow',fixture([0,0,18,2],[253,8,8,255]))
    rights={'allowed_purposes':['rule-learning'],'references':{q['id']:dict(status='authorized',uses=['rule-learning'],role='actor',sha256=q['sha256'],license='project-test-fixture',origin='synthetic diagnostic fixture',grant='owned diagnostic fixture use only') for q in refs}}
    d={'role':'actor','purpose':'rule-learning','policy_sha256':sha(canonical(rights)),'references':refs,'candidates':[candidate,broken]}
    o=root/'review.zip';r=run(root,rights,d,o)
    assert r['candidates'][0]['differences']==[] and len(r['candidates'][1]['differences'])>=2
    with zipfile.ZipFile(o) as z:assert z.namelist()==['report.json']
    q=copy.deepcopy(d);q['references'][0]['path']='missing.png'
    deny=copy.deepcopy(rights);deny['references']['alpha']['status']='denied';q['policy_sha256']=sha(canonical(deny))
    try:run(root,deny,q,root/'bad.zip');raise AssertionError('unlicensed ref accepted')
    except ValueError as e:assert 'not authorized' in str(e)
    q=copy.deepcopy(d);q['candidates']=[refs[0]]
    try:run(root,rights,q,root/'copy.zip');raise AssertionError('reference used as transfer candidate')
    except ValueError as e:assert 'not a transfer candidate' in str(e)
a.evidence.write_text(json.dumps({'section':187,'coarse_rules':len(r['model']['coarse_bands']),'distinct_candidate_passed':True,'deviant_candidate_features':[q['feature'] for q in r['candidates'][1]['differences']],
 'denied_before_read':True,'reference_reuse_rejected':True,'raster_exported':False,'scope':'synthetic diagnostic rights fixtures'},indent=2)+'\n')
