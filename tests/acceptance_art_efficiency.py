import argparse,json,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_grid import sha
from mossrail_art_efficiency import run
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
with tempfile.TemporaryDirectory() as t:
    root=Path(t);src=root/'background.png'
    src.write_bytes((ROOT/'demos/portable/ronda-neon-gerador/art/game/rua.png').read_bytes())
    cache=root/'cache';cache.mkdir()
    q={'id':'a-first','source':{'path':src.name,'sha256':sha(src.read_bytes())},'region':[8,8,64,64],'palette':[[10,20,30],[30,60,100],[110,150,240],[36,85,60]]}
    d={'max_attempts':3,'compare_dense':True,'batch':[q,{**q,'id':'b-repeat'},{**q,'id':'c-different','region':[9,8,64,64]}]}
    r=run(root,cache,d,root/'review.zip');first,repeat,different=r['results']
    assert [x['hit'] for x in r['results']]==[False,True,False]
    assert first['optimized']['samples']<first['dense']['samples'] and repeat['optimized']['samples']==0
    assert all(x['dense']['exact_rgba'] and x['optimized']['gpu_ns'] is None for x in r['results'])
    assert first['rgba_sha256']==repeat['rgba_sha256']!=different['rgba_sha256']
    try:run(root,cache,{**d,'max_attempts':2},root/'too-many.zip');raise AssertionError('batch limit ignored')
    except ValueError as e:assert 'attempt limit' in str(e)
a.evidence.write_text(json.dumps({'section':192,'measurements':r['results'],'identical_with_cache':True,'bounded_batch':True},indent=2)+'\n')
