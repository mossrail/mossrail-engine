"""One 24-tick native pickup replay verifies timing, feet, hand and release."""
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
JOB='fixtures/studio-grade/motion/courier-pickup.json'


def test(captures):
    p=subprocess.run([sys.executable,'tools/mossrail_studio_motion.py','--job',JOB,'--zip'],cwd=ROOT,
                     check=True,capture_output=True,timeout=30)
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        d=json.loads(z.read('review.json'))
        ik,fk=(d['fk_vs_ik'][k]['maxima'] for k in ('ik','fk'))
        assert d['sample_count']==24 and d['fps']==24 and d['fk_vs_ik']['ik']['ok']
        assert ik['slip']['value']<.005<fk['slip']['value']
        assert ik['reach']['value']<.013<fk['reach']['value'] and ik['penetration']['value']==0
        assert ik['velocity_jump']['value']<.025 and ik['acceleration']['value']<.018
        assert d['fk_vs_ik']['ik']['arcs'][0]['apex_error_ticks']==0
        assert abs(sum(d['blend_space'].values())-1)<1e-8
        assert d['transition']['start']['derivative_per_tick']==d['transition']['end']['derivative_per_tick']==0
        obj=d['object_interaction']
        assert obj['passed'] and obj['attached_tick']==10 and obj['released_tick']==17
        assert obj['frames'][10]['position']!=obj['frames'][16]['position']==obj['frames'][-1]['position']
        assert all(not x['penetration'] for x in obj['frames'])
        assert len(d['ragdoll'])==7 and d['ragdoll'][-1]['tick']==6
        names=['motion-00-front.png','motion-10-quarter.png','motion-17-quarter.png']
        if captures:
            captures.mkdir(parents=True,exist_ok=True)
        for n in names:
            buf=z.read(n)
            assert Image.open(io.BytesIO(buf)).convert('RGBA').getbbox() is not None
            if captures:
                (captures/n).write_bytes(buf)
        return {**d,'captures_verified':names}


if __name__=='__main__':
    print(json.dumps(test(Path(sys.argv[1]) if len(sys.argv)==2 else None),ensure_ascii=False,indent=2))
