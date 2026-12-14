"""One four-shot native lighting matrix (two hours and two cameras)."""
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
JOB='fixtures/studio-grade/light/arch-lighting.json'


def test(captures):
    p=subprocess.run([sys.executable,'tools/mossrail_studio_light.py','--job',JOB,'--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=30)
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        d=json.loads(z.read('review.json'))
        s=d['shots']; want=set(('clear-front','clear-oblique','rain-front','rain-oblique'))
        assert set(s)==want and d['backend']['kind']=='egl-opengl'
        assert len({q['png_sha256'] for q in s.values()})==4
        assert s['rain-front']['matrix']!=s['rain-oblique']['matrix']
        assert s['clear-front']['depth_sha256']==s['rain-front']['depth_sha256']
        assert s['clear-front']['atmosphere']['affected_pixels']==0
        assert s['rain-front']['atmosphere']['depth_limited_pixels']>500
        assert all(v['review']['silhouette']['edge_abs_luma_delta']['p50']>15 for v in s.values())
        assert all(v['review']['focus']['roi_median_signed_delta']>10 for v in s.values())
        assert all(v['review']['depth']['median_background_minus_subject']>0 for v in s.values())
        assert all(abs(q['analysis']['anchor_mean_delta_after_minus_before'])<16 for q in d['continuity'] if q['same_weather'])
        assert len({q['clock'] for q in s.values()})==2
        if captures:
            captures.mkdir(parents=True,exist_ok=True)
            for id in sorted(s):
                sample=z.read(id+'.png')
                assert Image.open(io.BytesIO(sample)).size==(144,104)
                (captures/(id+'.png')).write_bytes(sample)
        return {**d,'scope':'Reference capture via llvmpipe; not physical-monitor validation or production lighting approval.'}


if __name__=='__main__':
    print(json.dumps(test(Path(sys.argv[1]) if len(sys.argv)==2 else None),ensure_ascii=False,indent=2))
