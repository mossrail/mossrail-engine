"""Replay recorded strokes on a large logical canvas and enforce memory bounds."""
import argparse,io,subprocess,sys,zipfile
from copy import deepcopy
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import decode,encode,sha
from mossrail_creative_brush import replay,BYTES
JOB='fixtures/studio-grade/mossbrush/recorded-round.json'
def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path);a=p.parse_args()
    q=subprocess.run([sys.executable,'tools/mossrail_creative_brush.py','--job',JOB,'--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=15)
    z=zipfile.ZipFile(io.BytesIO(q.stdout));assert z.testzip() is None
    profile=decode(z.read('report.json'));image=z.read('preview.png');state=z.read('tiles.json')
    d=decode((ROOT/JOB).read_bytes());again,t,im=replay(d)
    assert state==t and image==im and profile['state_sha256']==sha(t)
    assert profile['size']==[4096,4096] and profile['resident_tile_payload_peak_bytes']<profile['tile_budget_bytes']
    assert max(x['at'][0] for x in decode(t))>120 # x reflection actually covers the far edge
    assert all(x['dab_instances']>0 and 0<x['latency']['p50_ns']<=x['latency']['p95_ns']<=x['latency']['p99_ns']<50_000_000
               for x in profile['strokes'])
    assert {s['mode'] for s in profile['strokes']}=={'pixel','ink','watercolor','mix','eraser'}
    changed=deepcopy(d);changed['seed']+=1;assert replay(changed)[0]['state_sha256']!=sha(t)
    cropped=deepcopy(d);cropped['strokes']=cropped['strokes'][:-1];_,_,without=replay(cropped)
    with Image.open(io.BytesIO(image)) as with_erase,Image.open(io.BytesIO(without)) as no_erase:
        assert sum(with_erase.getchannel('A').tobytes())<sum(no_erase.getchannel('A').tobytes())
    cap=deepcopy(d);cap['max_tile_bytes']=BYTES
    try:replay(cap)
    except ValueError as e:assert 'resident tile budget' in str(e)
    else:raise AssertionError('Sparse memory budget did not stop the run.')
    if a.evidence:a.evidence.mkdir(parents=True,exist_ok=True);(a.evidence/'brush-replay.zip').write_bytes(q.stdout)
    sys.stdout.buffer.write(encode({'verified':True,'canvas':[4096,4096],'presets':5,'state_sha256':sha(t),
                                   'deterministic_replay':True,'sparse_tile_bytes':profile['resident_tile_payload_peak_bytes'],
                                   'max_p99_dab_ns':max(s['latency']['p99_ns'] for s in profile['strokes']),
                                   'resident_budget_rejection':True,'eraser_lowered_alpha':True}))
if __name__=='__main__':main()
