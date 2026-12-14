import argparse,copy,json,sys,tempfile,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_benchmark import run,finish
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
fixtures=ROOT/'fixtures/art-intelligence'
d=json.loads((fixtures/'ronda-benchmark-pilot.json').read_text())
review=json.loads((fixtures/'ronda-benchmark-pilot-review.json').read_text())
with tempfile.TemporaryDirectory() as t:
    root=Path(t);l=root/'provenance-lock.json';b=root/'reviewer.zip';o=root/'review.zip'
    run(ROOT,d,l,b)
    with zipfile.ZipFile(b) as z:
        assert not any('regional' in n or 'dense' in n for n in z.namelist())
        assert b'dense' not in z.read('review-instructions.json') and b'palette' in z.read('review-instructions.json')
    r=finish(l,review,o)
    assert len(r['tasks'])==3 and all(q['pixel_equal'] for q in r['tasks'])
    assert r['quality_delta_points']['estimate']==0 and r['rework_delta']['estimate']==0
    bad=copy.deepcopy(review);bad['scores'][0]['tracks']['sample-one']['sha256']='0'*64
    try:finish(l,bad,root/'bad.zip');raise AssertionError('mismatched visual accepted')
    except ValueError as e:assert 'wrong raster' in str(e)
    invalid=copy.deepcopy(d);invalid['grants'].clear()
    try:run(ROOT,invalid,root/'bad-lock.json',root/'bad-blind.zip');raise AssertionError('unapproved refs accepted')
    except ValueError as e:assert 'stale grants' in str(e)
    with zipfile.ZipFile(o) as z:assert json.loads(z.read('report.json'))==r
a.evidence.write_text(json.dumps({'section':193,'status':'partial','pilot':r,'blind_review_sha_verified':True,
 'pending':['four exact Island concept reference PNG bytes','integrated Forager-inspired runnable game; collect/explore/attack, three boss phases, HUD, audio and gameplay captures','blind evaluation of that gameplay feedback rather than technical-only swatches'],
 'campaign_scope':'Ronda Neon art preparation only, no comparative engine parity claim'},indent=2)+'\n')
