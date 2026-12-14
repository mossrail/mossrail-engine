"""Evaluate all ten modifiers; compare incrementally recomposed and cold output."""
import argparse,io,subprocess,sys,zipfile
from pathlib import Path
from copy import deepcopy
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import decode,encode,sha
from mossrail_creative_modifiers import ordered
PATH='fixtures/studio-grade/modifiers/ordered-modifiers.json'
def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path);a=p.parse_args()
    original=(ROOT/PATH).read_bytes();d=decode(original)
    q=subprocess.run([sys.executable,'tools/mossrail_creative_modifiers.py','--job',PATH,'--zip'],cwd=ROOT,
                     check=True,capture_output=True,timeout=38)
    z=zipfile.ZipFile(io.BytesIO(q.stdout));assert z.testzip() is None;r=decode(z.read('report.json'))
    assert (ROOT/PATH).read_bytes()==original and r['original_input_sha256']==sha(encode(d['sources']))
    assert r['equal_full'] and r['same_selective_apply'] and r['baked_id']=='soft'
    assert r['output_sha256']==sha(z.read('output_after.json')) and z.read('output_before.json')!=z.read('output_after.json')
    assert r['stacks']['incremental']['reused']==['project'] and len(r['stacks']['full']['misses'])==10
    assert r['stats']['reduce']['triangle_equivalent']<r['stats']['twist']['triangle_equivalent']
    assert r['stats']['shell']['boundary_edges']==0 and r['stats']['repeat']['faces']==4
    assert len(r['stacks']['selective']['nodes'])==9 and 'soft' not in r['stacks']['selective']['nodes']
    q=deepcopy(d);q['stack'][0]['input']='reduce'
    try:ordered(q['stack'],q['sources'])
    except ValueError as e:assert 'Cycle' in str(e)
    else:raise AssertionError('Cycle passed validation.')
    if a.evidence:
        a.evidence.mkdir(parents=True,exist_ok=True)
        (a.evidence/'report.json').write_bytes(z.read('report.json'))
        (a.evidence/'baked-mesh.json').write_bytes(z.read('baked_mesh.json'))
    sys.stdout.buffer.write(encode({'verified':True,'modifiers_tested':10,'incremental_reused':['project'],
                                   'cold_and_incremental_identical':True,'bake_matches_unapplied':True,
                                   'cycle_rejected':True,'tris_before_decimate':r['stats']['twist']['triangle_equivalent'],
                                   'tris_after_decimate':r['stats']['reduce']['triangle_equivalent']}))
if __name__=='__main__':main()
