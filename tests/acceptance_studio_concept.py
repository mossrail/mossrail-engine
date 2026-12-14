"""One real generated contact sheet → reviewed export plus localized edit."""
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
D = 'fixtures/studio-grade/concept/'
BASE = 'fixtures/studio-grade/art-bible-viajante-concept-imagegen.png'


def cli(verb, file, archive=False):
    p = subprocess.run([sys.executable, 'tools/mossrail_studio_concept.py', verb, '--input', D + file]
                       + (['--zip'] if archive else []), cwd=ROOT, check=True, capture_output=True, timeout=35)
    if not archive:
        return json.loads(p.stdout)
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        return json.loads(z.read('review.json')), {n: z.read(n) for n in z.namelist() if n.endswith('.png')}


def run():
    plan = cli('plan', 'sheet-job.json')
    review, panels = cli('select', 'sheet-selection.json', True)
    ids = review['candidates']
    assert len(ids) == 2 and review['selection']['id'] == 'sheet-a'
    chosen = ids['sheet-a']
    assert chosen['job']['job_sha256'] == plan['job_sha256']
    assert len(panels) == 9 and chosen['image']['view_triplet']['scale_consistent']
    original = Image.open(ROOT / (D + 'sheet-a-imagegen.png')).convert('RGBA')
    for name, panel in panels.items():
        with Image.open(io.BytesIO(panel)) as image:
            r = chosen['image']['panels'][name.removesuffix('.png')]['roi_xyxy']
            assert image.convert('RGBA').tobytes() == original.crop(r).tobytes()

    region, adjusted = cli('region', 'scarf-edit.json', True)
    stats = region['region']
    assert stats['unmasked_rgba_preserved'] and stats['unmasked_changed_pixels'] == 0
    assert stats['changed_pixels'] > 15000 and stats['masked_mismatched_pixels'] == 0
    old = Image.open(ROOT / BASE).convert('RGBA')
    mask = Image.open(ROOT / (D + 'scarf-mask.png')).convert('L')
    with Image.open(io.BytesIO(adjusted['regional.png'])) as out:
        assert Image.composite(old, out.convert('RGBA'), mask).tobytes() == old.tobytes()
        assert out.getpixel((543, 503)) != old.getpixel((543, 503))
    return {'schema': 'mossrail.sg78-evidence/v1', 'selection': review, 'region': region,
            'panel_rgba_exact': True, 'native_sprite_readiness': False,
            'visual_review': {'poses': 'Frente, perfil direito e costas. Cachecol creme, casaco castanho e bolsa diagonal persistem; o perfil estreita a silhueta sem alterar a altura.',
                              'expressions': 'Sobrancelhas, olhos e boca distinguem neutralidade, sorriso e preocupação.',
                              'costumes': 'Capuz bordô para chuva e gorro/casaco azul para inverno.',
                              'regional_edit': 'Variante dourada de outro conceito do mesmo projeto, não o sprite final de jogo.'}}


if __name__ == '__main__':
    print(json.dumps(run(), ensure_ascii=False, indent=2))
