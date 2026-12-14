"""Play the authored cels in a real scene and measure continuity at contacts."""
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
JOB='fixtures/studio-grade/sprite-replay/ronda-animation.json'


def test(capture):
    p=subprocess.run([sys.executable,'tools/mossrail_studio_sprite_replay.py','--job',JOB,'--zip'],cwd=ROOT,
                     check=True,capture_output=True,timeout=45)
    d=json.loads((ROOT/JOB).read_text())
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        r=json.loads(z.read('review.json'))
        ticks=r['ticks']
        assert r['native_replay'] and len(ticks)==63 and r['max_pivot_y_error_px']==0
        assert {s['direction'] for s in ticks if s['segment']=='idle'}=={'left','right','up','down'}
        assert [s['phase'] for s in ticks if s['tick'] in (24,26,30,31)]==['idle','anticipation','smear','follow-through']
        assert [s['tick'] for s in ticks if 'staff-swing' in s['clock_cues']]==[30]
        assert ticks[8]['native_pivot']!=ticks[23]['native_pivot']
        assert ticks[39]['native_pivot']!=ticks[54]['native_pivot']
        assert 0<=r['max_support_residual_px']<=8 and any(s['support'] for s in ticks)
        assert len({s['cel'] for s in ticks if s['segment']=='walk'})==4
        assert len({s['cel'] for s in ticks if s['segment']=='run'})==4
        assert ticks[57]['cel']=='walk-3' and r['clock'][-1]['audit']['variant']=='short-step'
        seams={q['segment']['clip']:q['audit']['loop_seam'] for q in r['clock']}
        assert seams['idle']['exact'] and not seams['walk']['exact'] and not seams['run']['exact']
        assert len(r['source_inspection']['frames'])==16
        real=Image.open(ROOT/d['sheet']['path']).convert('RGBA')
        path='source-attack-2.png'
        im=Image.open(io.BytesIO(z.read(path))).convert('RGBA')
        coords=r['source_inspection']['frames']['attack-2']['source_crop_xyxy']
        assert im.tobytes()==real.crop(coords).tobytes()
        all_shots=['game-008.png','game-030.png','game-052.png',path]
        if capture:
            capture.mkdir(parents=True,exist_ok=True)
        for name in all_shots:
            buf=z.read(name)
            assert Image.open(io.BytesIO(buf)).getbbox() is not None
            if capture:
                (capture/name).write_bytes(buf)
        return {**r,'captures_verified':all_shots,'loop_continuity_limits':'Walk/run raw trimmed-sheet seam is not exact; the playback reanchors ground contact and reports residual. No animation combat logic or runtime machine is installed.'}


if __name__=='__main__':
    print(json.dumps(test(Path(sys.argv[1]) if len(sys.argv)==2 else None),ensure_ascii=False,indent=2))
