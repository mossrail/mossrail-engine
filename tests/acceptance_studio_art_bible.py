"""Single integration scenario for SG-77: author → compare → sign off → version."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BIBLE = 'fixtures/studio-grade/art-bible-ronda-neon.json'
REVIEW = 'fixtures/studio-grade/art-bible-viajante-review.json'
CANDIDATE = 'demos/portable/ronda-neon-gerador/art/game/viajante.png'
FRESH = 'fixtures/studio-grade/art-bible-viajante-concept-imagegen.png'
FRESH_REVIEW = 'fixtures/studio-grade/art-bible-viajante-concept-review.json'
NEGATIVE = 'fixtures/workshop/courier-front.png'
CLI = 'tools/mossrail_studio_art_bible.py'


def call(verb, *args, bible=BIBLE, result=0):
    cp = subprocess.run([sys.executable, CLI, verb, '--bible', bible, *args], cwd=ROOT,
                        capture_output=True, text=True, timeout=30)
    assert cp.returncode == result, (verb, cp.returncode, cp.stderr, cp.stdout[:300])
    if result == 2:
        return json.loads(cp.stderr)
    return json.loads(cp.stdout)


def run():
    with tempfile.TemporaryDirectory(prefix='studio-art-bible-', dir=ROOT) as tmp:
        def save(name, data):
            path = Path(tmp) / name
            path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf8')
            return str(path.relative_to(ROOT))
        validated = call('validate')
        bible = call('export')
        assert sorted(bible['profiles']) == validated['profiles'] == ['guardiao', 'rua-noturna', 'viajante']
        q = call('query', '--profile', 'viajante')
        assert q['profile'] == bible['profiles']['viajante']
        draft = save('draft.json', {k: bible[k] for k in ('id', 'profiles')})
        assert call('create', bible=draft) == bible

        flags = ('--profile', 'viajante', '--candidate', CANDIDATE)
        compared = call('compare', *flags, '--signoff', REVIEW)
        assert compared['status'] == 'approved_with_exceptions' and not compared['findings']
        assert compared['candidate']['width'] == 14 and compared['candidate']['height'] == 30
        assert compared['references']['positive'] and compared['references']['negative']
        wrong = call('compare', '--profile', 'viajante', '--candidate', NEGATIVE, result=3)
        assert wrong['status'] == 'outside_limits' and {'max_width', 'max_height'} <= wrong['findings'].keys()
        revised = json.loads(json.dumps(q['profile']))
        revised['composition'] += ' Teste de revisão sem sobrescrever a edição aprovada.'
        patch = save('changes.json', {'viajante': revised})
        v2 = call('revise', '--changes', patch)
        assert v2['version'] == 2 and v2['parent'] == validated['bible_sha256']
        v2path = save('v2.json', v2)
        stale = call('compare', *flags, '--signoff', REVIEW, bible=v2path, result=2)
        assert stale['code'] == 'MR_ART_BIBLE_INVALID'
        newer = call('compare', '--profile', 'viajante', '--candidate', FRESH, '--signoff', FRESH_REVIEW, result=3)
        assert newer['status'] == 'rejected' and 'max_height' in newer['findings']
        return {'schema': 'mossrail.sg77-evidence/v1', 'validated': validated, 'reviewed_game_export': compared,
                'negative_control': wrong, 'fresh_concept': newer,
                'v2_parent': v2['parent'], 'stale_signoff': stale}


if __name__ == '__main__':
    print(json.dumps(run(), indent=2, ensure_ascii=False))
