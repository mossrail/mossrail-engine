"""Single real asset edit, review, atlas and capture scenario for SG-79."""
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from mossrail_studio_pixel_metrics import analyze
from mossrail_studio_pixel_layers import verify_extrusion

JOB = 'fixtures/studio-grade/pixel-ronda-review.json'


def run(captures):
    result = subprocess.run([sys.executable, 'tools/mossrail_studio_pixel.py', '--job', JOB, '--zip'],
                            cwd=ROOT, check=True, capture_output=True, timeout=30)
    d = json.loads((ROOT / JOB).read_text())
    with zipfile.ZipFile(io.BytesIO(result.stdout)) as z:
        e = json.loads(z.read('review.json'))
        assert all(o['pixels_changed'] > 0 for o in e['edits']['operations'])
        assert e['after']['palette']['passed'] and e['preview_grid']['grid']['passed']
        assert e['preflight']['alpha'] == e['after']['alpha']
        assert e['after']['alpha']['transparent'] > 0
        assert e['comparison']['different_pixels'] == e['edits']['changed_pixels'] == 90
        assert e['pixel']['visible'] and e['pixel']['cluster']['pixels'] >= 1
        get = lambda n: Image.open(io.BytesIO(z.read(n))).convert('RGBA')
        original = Image.open(ROOT / d['pack']['viajante']['path']).convert('RGBA')
        native, zoom, onion, layer, atlas = (get(n) for n in ('native.png', 'zoom.png', 'onion.png', 'layer-composite.png', 'atlas.png'))
        assert native.tobytes() == get('retouched.png').tobytes()
        assert zoom.tobytes() == native.resize((56, 120), Image.Resampling.NEAREST).tobytes()
        assert onion.size == layer.size == native.size == (14, 30) and onion.tobytes() != native.tobytes()
        actual = {(x, y) for y in range(native.height) for x in range(native.width)
                  if native.getpixel((x,y)) != original.getpixel((x,y))}
        assert actual and actual <= {tuple(pair) for pair in d['mask']}
        damaged = zoom.copy()
        sx, sy = e['pixel']['x'] * 4, e['pixel']['y'] * 4
        damaged.putpixel((sx, sy), (1, 254, 3, 255))
        p = ['#%02x%02x%02x' % tuple(v) for v in d['palette']]
        rejected = analyze(damaged, scale=4, anchor=(1,0), palette=p)
        assert not rejected['grid']['passed'] and rejected['grid']['violating_blocks'] == 1
        assert rejected['palette']['off_palette_pixels'] == 1
        assert all(a['guard_matches_edge'] and a['rgba_exact'] for a in e['atlas'].values())
        a = e['atlas']['guardiao']
        x0,y0,x1,y1 = a['content_xyxy']
        atlas.putpixel((x0-1,y0-1), (0,255,0,255))
        assert not verify_extrusion(atlas, (x0,y0,x1-x0,y1-y0), a['padding'])
        if captures:
            captures.mkdir(parents=True, exist_ok=True)
            for name in ('native.png','zoom.png','onion.png','atlas.png'):
                (captures / name).write_bytes(z.read(name))
    return {**e, 'negative_grid_and_palette': rejected, 'gutter_corruption_detected': True,
            'status': 'isolated-fixture-accepted', 'production_asset_unchanged': True}


if __name__ == '__main__':
    c = Path(sys.argv[1]) if len(sys.argv) == 2 else None
    print(json.dumps(run(c), ensure_ascii=False, indent=2))
