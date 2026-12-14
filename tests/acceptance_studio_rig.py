"""Sample a modular biped at extreme views and audit native deformation."""
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
JOB='fixtures/studio-grade/rig/courier-rig.json'


def test(captures):
    p=subprocess.run([sys.executable,'tools/mossrail_studio_rig.py','--job',JOB,'--zip'],cwd=ROOT,
                     check=True,capture_output=True,timeout=45)
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        d=json.loads(z.read('review.json'))
        p0,p1,p2=d['expressions_tested']
        assert d['lod_triangles']=={'near':204,'low':156}
        assert not any(a['counts']['crossing'] for a in p0['intersection']['pairs'])
        assert any(a['counts']['crossing']>=8 for a in p2['intersection']['pairs'])
        assert p0['morph_displaced_vertices']==0 and p1['morph_displaced_vertices']==4 and p2['morph_displaced_vertices']==12
        assert p1['facial_and_sockets']['weights']['lip-up']==720000
        assert p2['facial_and_sockets']['weights']['coat-correct']==1000000
        sockets=lambda a:{q['id']:q['position'] for q in a['facial_and_sockets']['attachments']}
        a,b=sockets(p0),sockets(p1)
        assert set(a)=={'socket-eye-l','socket-eye-r','hair-cap','scarf-clothes','socket-glove'}
        assert a['socket-glove']!=b['socket-glove'] and a['socket-eye-l']!=b['socket-eye-l']
        head=next(x for x in d['rig_proportions'] if x['id']=='head')
        assert abs(head['target'][1]-1.04)<1e-9 and abs(head['source'][1]-.8)<1e-9
        assert all(q['camera_verified'] and q['iou_ppm']>=940000 for a in (p0,p1,p2)
                   for q in a['lod_silhouette'].values())
        shots=('bind-near-front.png','reach-near-quarter.png','crossed-near-quarter.png','crossed-low-quarter.png')
        if captures:
            captures.mkdir(parents=True,exist_ok=True)
        for n in shots:
            raw=z.read(n)
            assert Image.open(io.BytesIO(raw)).convert('RGBA').getbbox() is not None
            if captures:
                (captures/n).write_bytes(raw)
        return {**d,'captures_verified':shots,'scope':'Technical character blockout; reported crossings reject the extreme poses as production-ready.'}


if __name__=='__main__':
    print(json.dumps(test(Path(sys.argv[1]) if len(sys.argv)==2 else None),ensure_ascii=False,indent=2))
