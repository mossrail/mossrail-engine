"""One local fictional battle, visual safety heuristics and particle budgets."""
import io,json,subprocess,sys,zipfile
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
def test(dst):
    r=subprocess.run([sys.executable,'tools/mossrail_studio_vfx_combat.py','--job','fixtures/studio-grade/vfx/orchard-vfx.json','--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=20)
    with zipfile.ZipFile(io.BytesIO(r.stdout)) as z:
        d=json.loads(z.read('review.json'))
        assert {k for a in d['actions'] for k in a['presets']}=={'impact','magic','smoke','water','fire'}
        assert {a['tier'] for a in d['actions']}=={'support','contact','critical'}
        warn=d['warnings'][0]
        assert warn['end']-warn['start']>=12
        assert all(x['p50_abs_delta']>=38 for x in d['reduced']['telegraphs'])
        assert d['reduced']['flash']['peak_local_positive_ppm']<=d['normal']['flash']['peak_local_positive_ppm']
        assert d['budget']['compute']['verified'] and d['budget']['compute']['cases']>0
        assert d['budget']['far']['peak_live']<d['budget']['near']['peak_live']<=d['budget']['limit']
        assert any(q['changed_pixels'] for f in d['frames'] for q in f['normal']['layers'] if q['layer']=='ripples')
        assert any(q['changed_pixels'] for f in d['frames'] for q in f['normal']['layers'] if q['layer']=='trails')
        if dst:
            dst.mkdir(parents=True,exist_ok=True)
            for i in {warn['start'],d['actions'][0]['frame']}:
                for m in ('normal','reduced'):
                    name=f'{m}-{i:02}.png'; b=z.read(name)
                    assert Image.open(io.BytesIO(b)).size==(280,132)
                    (dst/name).write_bytes(b)
        return d
if __name__=='__main__':
    print(json.dumps(test(Path(sys.argv[1]) if len(sys.argv)==2 else None),ensure_ascii=False,indent=2))
