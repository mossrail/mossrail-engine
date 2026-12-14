import argparse,json,sys,tempfile
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_grid import sha
from mossrail_art_palette_registry import canonical
from mossrail_art_visual_identity import run
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
with tempfile.TemporaryDirectory() as d:
    root=Path(d)
    def pin(k,v):
        f=root/(k+'.png');Image.fromarray(v).save(f)
        return {'id':k,'role':'actor','path':f.name,'sha256':sha(f.read_bytes())}
    def make(col,hole=False):
        im=np.zeros((20,20,4),np.uint8);im[3:17,5:15]=col
        if hole:im[5:15,7:13]=0
        return im
    A=make([100,125,150,255]);B=make([80,110,145,255],True);C=make([255,0,0,255])
    a1,a2,a3,ref=[pin(k,v) for k,v in [('primary',A),('distinct',B),('drift',C),('external',A)]]
    vocab={'id':'demo-vocab','weights':[.4,.35,.25],'review_similarity':.98,'min_role_diversity':.12,
      'roles':{'actor':{'description':'Restrained cool mid-tone characters with variable outlines','features':{'mean_chroma':[.12,.55]}}}}
    rights={'external':dict(revision=ref['sha256'],scope='internal-similarity-review',grant='owned diagnostic fixture')}
    job=dict(vocabulary=vocab,vocabulary_sha256=sha(canonical(vocab)),assets=[a1,a2,a3],reference_assets=[ref],rights=rights,rights_sha256=sha(canonical(rights)))
    r=run(root,job,root/'review.zip');assert [(q['a'],q['b']) for q in r['review_signals']]==[('primary','external')]
    assert [q['asset'] for q in r['vocabulary_drift']]==['drift'] and not r['diversity']['actor']['below_target']
    bad={**job,'rights':{},'rights_sha256':sha(canonical({}))}
    try:run(root,bad,root/'bad.zip');raise AssertionError('unauthorized reference was compared')
    except ValueError as e:assert 'not authorized' in str(e)
a.evidence.write_text(json.dumps({'section':190,'reference_overlap_score':r['review_signals'][0]['score'],'diversity':r['diversity'],'drift':r['vocabulary_drift'],'unauthorized_ref_rejected':True,'fixture_only':True},indent=2)+'\n')
