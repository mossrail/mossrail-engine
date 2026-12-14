"""Exercise the published asset-build CLI against real files and private cache."""
import hashlib
import io
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
import wave

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
IMAGE = ROOT / 'docs' / 'evidence' / 'scene-visual-clareira.png'


def digest(data):
    return hashlib.sha256(data).hexdigest()


class AssetBuild(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='mr-assets-')
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.files = self.root / 'sources'
        self.files.mkdir()
        shutil.copyfile(IMAGE, self.files / 'clareira.png')
        for name, value in [('source', 1), ('dependent', 2), ('independent', 3)]:
            (self.files / f'{name}.json').write_text(json.dumps({'value': value}))
        (self.files / 'independent.json').write_text(json.dumps({'values': list(range(20_000))}))
        self.profile = dict(platform='desktop', max_image_edge=4096, thumb_edge=32,
                            compression=6, audio_rate=24000)
        self.plan = dict(schema='mossrail.asset-build/v1', profile=self.profile, assets=[
            self.asset('source', 'source.json', 'data', []),
            self.asset('dependent', 'dependent.json', 'data', ['source']),
            self.asset('independent', 'independent.json', 'data', []),
            self.asset('clareira', 'clareira.png', 'image', []),
        ])
        self.write_plan()

    def asset(self, id_, file, kind, deps):
        relative = f'sources/{file}'
        return dict(id=id_, path=relative, sha256=digest((self.root / relative).read_bytes()),
                    kind=kind, deps=deps, license='Declared local test use only',
                    origin='authored', author='Mossrail')

    def write_plan(self):
        (self.root / 'plan.json').write_text(json.dumps(self.plan))

    def invoke(self, *args):
        return subprocess.run([ROOT / 'mossrail', '--workspace', self.root, 'asset-build',
                               '--plan', 'plan.json', '--cache', 'cache', *args],
                              capture_output=True, timeout=25)

    def report(self):
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertEqual(result.stderr, b'')
        report = json.loads(result.stdout)
        self.assertEqual(report['schema'], 'mossrail.asset-build-report/v1')
        self.assertEqual(report['profile'], self.profile)
        return {row['id']: row for row in report['entries']}

    def failure(self, code=None, *args):
        result = self.invoke(*args)
        self.assertNotEqual(result.returncode, 0, result.stdout.decode(errors='replace'))
        self.assertEqual(result.stdout, b'')
        observed = json.loads(result.stderr)['diagnostics'][0]['code']
        if code is not None:
            self.assertEqual(observed, code)
        self.assertIsInstance(observed, str)
        return observed

    def snapshot(self):
        return {str(path.relative_to(self.root)): digest(path.read_bytes())
                for path in self.root.glob('cache/**/*') if path.is_file()}

    def test_map_reference_requires_explicit_pinned_dependency(self):
        tmx = (b'<map orientation="orthogonal" width="1" height="1" tilewidth="16" tileheight="16">'
               b'<imagelayer><image source="clareira.png"/></imagelayer></map>')
        (self.files / 'example.tmx').write_bytes(tmx)
        row = self.asset('map', 'example.tmx', 'data', [])
        self.plan['assets'].append(row)
        self.write_plan()
        self.failure('MR_ASSET_REFERENCE')
        row['deps'] = ['clareira']
        self.write_plan()
        report = self.report()
        self.assertEqual(report['map']['metadata']['declared_references'], ['clareira.png'])
        self.assertEqual(report['map']['deps'], {'clareira': report['clareira']['key']})
        artifact = self.invoke('--emit', 'map', '--artifact', 'tmx')
        self.assertEqual((artifact.returncode, artifact.stdout), (0, tmx))
        self.plan['profile'] = dict(reversed(tuple(self.profile.items())))
        self.write_plan()
        self.assertTrue(all(row['cache_hit'] for row in self.report().values()))

    def test_repeatable_cache_thumbnail_and_exact_emit(self):
        cold, hot = self.report(), self.report()
        self.assertEqual(set(cold), {'source', 'dependent', 'independent', 'clareira'})
        self.assertTrue(all(not row['cache_hit'] for row in cold.values()))
        self.assertTrue(all(row['cache_hit'] for row in hot.values()))
        for id_, row in cold.items():
            with self.subTest(asset=id_):
                self.assertEqual({**row, 'cache_hit': True}, hot[id_])
                asset = next(item for item in self.plan['assets'] if item['id'] == id_)
                self.assertEqual(row['source_sha256'], asset['sha256'])
                for artifact in row['artifacts']:
                    emitted = self.invoke('--emit', id_, '--artifact', artifact['suffix'])
                    self.assertEqual(emitted.returncode, 0, emitted.stderr.decode())
                    self.assertEqual(len(emitted.stdout), artifact['bytes'])
                    self.assertEqual(digest(emitted.stdout), artifact['sha256'])
                    cursor = 0
                    for chunk in artifact['stream_chunks']:
                        self.assertEqual(chunk['offset'], cursor)
                        end = cursor + chunk['bytes']
                        self.assertGreater(chunk['bytes'], 0)
                        self.assertLessEqual(chunk['bytes'], 65_536)
                        self.assertEqual(digest(emitted.stdout[cursor:end]), chunk['sha256'])
                        cursor = end
                    self.assertEqual(cursor, len(emitted.stdout))
        self.assertTrue(any(len(row['stream_chunks']) > 1 for row in cold['independent']['artifacts']))
        thumb = next(row for row in cold['clareira']['artifacts'] if 'thumb' in row['suffix'])
        result = self.invoke('--emit', 'clareira', '--artifact', thumb['suffix'])
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertEqual(result.stdout[:8], b'\x89PNG\r\n\x1a\n')
        self.assertEqual(result.stdout[12:16], b'IHDR')
        width, height = struct.unpack('>II', result.stdout[16:24])
        self.assertEqual(max(width, height), 32)
        self.assertGreater(width, height)
        primary = self.invoke('--emit', 'clareira', '--artifact', 'png')
        self.assertEqual(primary.returncode, 0, primary.stderr.decode())
        with Image.open(io.BytesIO(primary.stdout)) as actual, Image.open(IMAGE) as reviewed:
            self.assertEqual(actual.mode, 'RGBA')
            self.assertEqual(actual.size, reviewed.size)
            self.assertEqual(actual.tobytes(), reviewed.convert('RGBA').tobytes())
        self.assertEqual((self.files / 'clareira.png').read_bytes(), IMAGE.read_bytes())

    def test_approved_audio_is_real_normalized_pcm(self):
        original = ROOT / 'fixtures' / 'workshop' / 'bank-loop.wav'
        shutil.copyfile(original, self.files / 'bank-loop.wav')
        self.plan['assets'] = [self.asset('bank', 'bank-loop.wav', 'media', [])]
        self.write_plan()
        entry = self.report()['bank']
        canonical = self.invoke('--emit', 'bank', '--artifact', 'wav')
        self.assertEqual(canonical.returncode, 0, canonical.stderr.decode())
        self.assertEqual(entry['artifacts'][0]['sha256'], digest(canonical.stdout))
        with wave.open(io.BytesIO(canonical.stdout), 'rb') as wav:
            self.assertEqual(wav.getframerate(), self.profile['audio_rate'])
            self.assertEqual(wav.getsampwidth(), 2)
            self.assertEqual(wav.getnframes(), entry['metadata']['samples'])
            self.assertGreater(wav.getnframes(), 0)
            pcm = wav.readframes(wav.getnframes())
            self.assertTrue(any(pcm))
        self.assertTrue(self.report()['bank']['cache_hit'])
        self.assertEqual((self.files / 'bank-loop.wav').read_bytes(), original.read_bytes())

    def test_stale_pin_and_dependency_invalidation(self):
        cold = self.report()
        before = self.snapshot()
        raw = b'{"value":999}\n'
        (self.files / 'source.json').write_bytes(raw)
        self.failure('MR_ASSET_PIN')
        self.assertEqual(before, self.snapshot())
        self.plan['assets'][0]['sha256'] = digest(raw)
        self.write_plan()
        after = self.report()
        for id_ in ('source', 'dependent'):
            self.assertNotEqual(after[id_]['key'], cold[id_]['key'])
            self.assertFalse(after[id_]['cache_hit'])
        for id_ in ('independent', 'clareira'):
            self.assertEqual(after[id_]['key'], cold[id_]['key'])
            self.assertTrue(after[id_]['cache_hit'])
        self.assertEqual(after['dependent']['source_sha256'], cold['dependent']['source_sha256'])

    def test_preflight_rejects_unknown_dependencies_and_cycle(self):
        self.plan['assets'][0]['deps'] = ['missing']
        self.write_plan()
        self.failure('MR_ASSET_PLAN')
        self.assertEqual(self.snapshot(), {})
        self.plan['assets'][0]['deps'] = ['dependent']
        self.write_plan()
        self.failure('MR_ASSET_PLAN')
        self.assertEqual(self.snapshot(), {})

    def test_symlink_source_and_lfs_pointer_are_not_compiled(self):
        p = self.files / 'source.json'
        before = p.read_bytes()
        p.rename(self.files / 'real.json')
        p.symlink_to('real.json')
        self.failure('MR_PATH')
        self.assertEqual(self.snapshot(), {})
        p.unlink()
        p.write_bytes(before)
        pointer = b'version https://git-lfs.github.com/spec/v1\noid sha256:' + b'1' * 64 + b'\nsize 55\n'
        p.write_bytes(pointer)
        self.plan['assets'][0]['sha256'] = digest(pointer)
        self.write_plan()
        self.failure('MR_ASSET_LFS')
        self.assertEqual(self.snapshot(), {})


if __name__ == '__main__':
    unittest.main()
