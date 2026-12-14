"""One two-route native pacing exercise and an authored blockout gate."""
import io,json,subprocess,sys,zipfile
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
def test(out):
    p=subprocess.run([sys.executable,'tools/mossrail_studio_pacing.py','--job','fixtures/studio-grade/pacing/ronda-pacing.json','--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=25)
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        d=json.loads(z.read('review.json')); a=d['sessions']['direct']['review'];b=d['sessions']['detour']['review']
        assert d['blockout']['passed'] and d['blockout']['distribution']['enemies']==1
        assert a['ok'] and b['ok'] and a['goal_ticks']==[178] and b['goal_ticks']==[198]
        assert a['secret_zones_seen']==[] and b['secret_zones_seen']==['west-cache']
        assert not a['backtrack_count'] and b['backtrack_count']==1
        assert a['tutorial']['visible_ticks_before_zone']==11 and b['tutorial']['visible_ticks_before_zone']==31
        assert a['recovery'][0]['rest_after_ticks']==b['recovery'][0]['rest_after_ticks']==2
        assert all(any('interact' in e['events'] for e in r['events']) for r in d['sessions'].values())
        if out:
            out.mkdir(parents=True,exist_ok=True)
            for name in z.namelist():
                if name.endswith('.png'):
                    b=z.read(name); assert Image.open(io.BytesIO(b)).getbbox(); (out/name).write_bytes(b)
        return d
if __name__=='__main__':
    print(json.dumps(test(Path(sys.argv[1]) if len(sys.argv)==2 else None),ensure_ascii=False,indent=2))
