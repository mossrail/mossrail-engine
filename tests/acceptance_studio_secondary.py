"""A short native extreme-motion take across cloth/chain LOD and bake."""
import hashlib
import io
import json
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
JOB='fixtures/studio-grade/secondary/courier-gust.json'


def test(captures):
    p=subprocess.run([sys.executable,'tools/mossrail_studio_secondary.py','--job',JOB,'--zip'],cwd=ROOT,
                     check=True,capture_output=True,timeout=30)
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        r=json.loads(z.read('review.json'))
        h,l,m=(r['profiles'][k] for k in ('high','low','mobile'))
        assert r['ticks']==34 and r['fps']==60
        assert all(p['pins_exact'] for p in (h,l,m)) and not m['collision_claim']
        assert h['ops_per_character']>l['ops_per_character']>m['ops_per_character']==0
        assert h['max_constraint_error_m']<.004 and l['max_constraint_error_m']<.008
        assert max(h['max_penetration_m'],l['max_penetration_m'])<1e-6
        assert h['max_per_tick_travel_m']<.18 and l['max_per_tick_travel_m']<.22
        assert all(a['max_length_error']<.001 and a['saturation_frames']==0 for a in r['chains'].values())
        for name,receipt in r['bakes'].items():
            b=z.read(name+'.mossbake')
            magic,n,k=struct.unpack_from('<4sHH',b)
            assert magic==b'MSB1' and n==34 and k==receipt['points_per_frame'] and len(b)==8+12*n*k
            assert hashlib.sha256(b).hexdigest()==receipt['sha256'] and receipt['max_component_error_m']<=0.0005
        assert r['bakes']['hair']['sha256']!=r['bakes']['hair-mobile']['sha256']
        snaps=('frame-08-high.png','frame-17-high.png','frame-17-mobile.png')
        if captures:
            captures.mkdir(parents=True,exist_ok=True)
        for name in snaps:
            png=z.read(name)
            assert Image.open(io.BytesIO(png)).convert('RGBA').getbbox()
            if captures:
                (captures/name).write_bytes(png)
        if captures:
            (captures/'high.mossbake').write_bytes(z.read('high.mossbake'))
        return {**r,'captures_verified':snaps,'scope':'Fixed-step point constraints, sphere clipping checks; not self-collision, swept cape or device benchmarking.'}


if __name__=='__main__':
    print(json.dumps(test(Path(sys.argv[1]) if len(sys.argv)==2 else None),ensure_ascii=False,indent=2))
