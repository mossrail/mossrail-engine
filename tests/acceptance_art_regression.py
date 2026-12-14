import argparse,copy,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_grid import sha
from mossrail_art_palette_registry import canonical
from mossrail_art_regression import run
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
with tempfile.TemporaryDirectory() as d:
    root=Path(d)
    def pin(k,v):
        f=root/(k+'.png');Image.fromarray(v).save(f);return dict(path=f.name,sha256=sha(f.read_bytes()))
    ref=np.full((20,20,4),[10,20,30,255],np.uint8)
    golden=pin('golden',ref);inside=ref.copy();inside[4,4,:3]=80
    good=pin('inside',inside);bad=inside.copy();bad[0,0,:3]=80;bad=pin('outside',bad)
    keys={k:Ed25519PrivateKey.generate() for k in ('creator','reviewer')}
    policy={'sessions':{k:{'public_key':v.public_key().public_bytes_raw().hex(),'role':k,'principal':'person-'+k} for k,v in keys.items()}}
    policy_pin=sha(canonical(policy))
    db={'schema':'mossrail.art-goldens/v1','version':1,'review_policy_sha256':policy_pin,'goldens':{'actor':dict(image=golden,regions=[dict(id='hand',box=[3,3,5,5],max_changed=1,tolerance=0,reason='One pixel is reserved for reviewed hand motion')])}}
    job=dict(asset='actor',expect_baseline=sha(canonical(db)),candidate=good)
    assert run('check',root,db,job,root/'good.zip')['passed']
    src=root/'goldens.json';src.write_text(json.dumps(db));j=root/'job.json';j.write_text(json.dumps({**job,'candidate':bad}))
    output=root/'ci.zip';process=subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_regression.py'),'check',str(root),str(src),str(j),str(output)])
    assert process.returncode==1
    with zipfile.ZipFile(output) as z:report=json.loads(z.read('report.json'))
    assert report['outside_bbox']==[0,0,1,1] and report['outside_scope']==1
    ledger=dict(asset='actor',policy_sha256=policy_pin,events=[])
    for i,k in enumerate(keys,1):
        e=dict(asset='actor',session=k,kind='submit' if i==1 else 'approve',seq=i,revision=good['sha256'],parent=None if i==1 else sha(canonical(ledger['events'][0])),evidence=[good],note='Approved fixture crop for golden update')
        ledger['events'].append(dict(body=e,signature=keys[k].sign(canonical(e)).hex()))
    try:run('promote',root,db,{**job,'policy':policy,'approval':{**ledger,'events':ledger['events'][:1]}},root/'unapproved.zip');raise AssertionError('unapproved promotion')
    except ValueError as e:assert 'independent approval' in str(e)
    updated=run('promote',root,db,{**job,'policy':policy,'approval':ledger},root/'new.zip')
    with zipfile.ZipFile(root/'new.zip') as z:assert json.loads(z.read('goldens.json'))['version']==2
    assert updated['promoted'] and json.loads(src.read_text())==db
a.evidence.write_text(json.dumps({'section':189,'ci_failure_exit':1,'outside_bbox':report['outside_bbox'],'allowed_region':report['regions'][0],'promoted_version':2,'independent_gate':True,'original_baseline_untouched':True},indent=2)+'\n')
