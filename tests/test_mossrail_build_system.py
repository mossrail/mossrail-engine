"""Real local compiler, cache, debug symbols and signed archive CLI checks."""
import gzip
import hashlib
import io
import json
import platform
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]


def sha(data):
    return hashlib.sha256(data).hexdigest()


class BuildSystem(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='mr-build-system-')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def cli(self, *args, workspace=None, timeout=100):
        return subprocess.run([ROOT / 'mossrail', '--workspace', workspace or self.root,
                               'build-system', *args], capture_output=True, timeout=timeout)

    def good(self, process):
        self.assertEqual(process.returncode, 0, process.stderr.decode())
        self.assertEqual(process.stderr, b'')
        return process.stdout

    def json_report(self, process):
        return json.loads(self.good(process))

    def keypair(self, name='ephemeral'):
        if shutil.which('openssl') is None:
            self.fail('The Ed25519 integration suite requires actual OpenSSL')
        private, public = self.root / f'{name}.key', self.root / f'{name}.pub'
        subprocess.run(['openssl', 'genpkey', '-algorithm', 'ED25519', '-out', private],
                       capture_output=True, timeout=10, check=True)
        private.chmod(0o600)
        subprocess.run(['openssl', 'pkey', '-in', private, '-pubout', '-out', public],
                       capture_output=True, timeout=10, check=True)
        return private, public

    def run_build(self, mode='incremental', profile='development', *opts):
        return self.json_report(self.cli('run', '--profile', profile, '--mode', mode, '--jobs', '2',
                                         '--target', 'probe', '--toolchain', 'native', *opts))

    def build_path(self, receipt):
        artifact = receipt['artifact']
        if isinstance(artifact, dict):
            artifact = artifact['path']
        path = self.root / artifact
        self.assertTrue(path.is_file(), artifact)
        self.assertTrue(path.is_relative_to(self.root))
        self.assertEqual(path.read_bytes()[:4], b'\x7fELF')
        return path

    def test_incremental_full_and_profile_flags_actual_compiler(self):
        cold = self.run_build()
        artifact = self.build_path(cold)
        binary = artifact.read_bytes()
        self.assertEqual(cold['schema'], 'mossrail.build-report/v1')
        self.assertEqual(cold['changed'], ['runtime_ecs_test'])
        self.assertFalse(cold['cache_hit'])
        self.assertEqual(cold['sha256'], sha(binary))
        self.assertEqual(cold['bytes'], len(binary))
        self.assertEqual(cold['compiler']['sha256'], sha(Path('/usr/bin/g++').resolve().read_bytes()))
        warm = self.run_build()
        self.assertEqual(warm['changed'], [])
        self.assertTrue(warm['cache_hit'])
        self.assertEqual(warm['rebuilt_objects'], 0)
        self.assertEqual(binary, self.build_path(warm).read_bytes())
        full = self.run_build('full')
        self.assertEqual(full['changed'], ['runtime_ecs_test'])
        self.assertFalse(full['cache_hit'])
        self.assertEqual(binary, self.build_path(full).read_bytes())
        self.assertEqual(cold['cache_key'], warm['cache_key'])
        self.assertEqual(cold['cache_key'], full['cache_key'])
        release = self.run_build('incremental', 'release')
        self.assertNotEqual(cold['cache_key'], release['cache_key'])
        self.assertNotEqual(binary, self.build_path(release).read_bytes())
        self.assertIn('-g', cold['make_vars']['CXXFLAGS'].split())
        self.assertIn('-DNDEBUG', release['make_vars']['CXXFLAGS'].split())
        for name, row in [('cold.json', cold), ('full.json', full), ('release.json', release)]:
            (self.root / name).write_text(json.dumps(row))
        same = self.json_report(self.cli('compare', '--left', 'cold.json', '--right', 'full.json'))
        different = self.json_report(self.cli('compare', '--left', 'cold.json', '--right', 'release.json'))
        self.assertTrue(same['reproducible'])
        self.assertFalse(different['reproducible'])
        self.assertIn('artifacts', different['mismatches'])

        artifact.write_bytes(binary[:-1] + bytes([binary[-1] ^ 1]))
        invalid = self.cli('run', '--profile', 'development', '--mode', 'incremental',
                           '--target', 'probe', '--toolchain', 'native', '--jobs', '2')
        self.assertNotEqual(invalid.returncode, 0)
        self.assertEqual(invalid.stdout, b'')
        self.assertEqual(json.loads(invalid.stderr)['diagnostics'][0]['code'], 'MR_BUILD_CACHE')
        repaired = self.run_build('full')
        self.assertFalse(repaired['cache_hit'])
        self.assertEqual(self.build_path(repaired).read_bytes(), binary)

    def test_inspect_split_debug_and_reject_overwrite(self):
        original = self.build_path(self.run_build())
        binary = original.read_bytes()
        relative = original.relative_to(self.root)
        info = self.json_report(self.cli('inspect', '--file', relative))
        self.assertIn(sha(binary), json.dumps(info))
        split = self.json_report(self.cli('split-debug', '--file', relative,
                                          '--output', 'stripped.elf', '--debug', 'symbols.elf'))
        self.assertTrue(split)
        stripped = self.root / 'stripped.elf'
        symbols = self.root / 'symbols.elf'
        self.assertLess(stripped.stat().st_size, original.stat().st_size)
        self.assertEqual(symbols.read_bytes()[:4], b'\x7fELF')
        self.assertEqual(original.read_bytes(), binary)
        def sections(path):
            return subprocess.run(['readelf', '-SW', path], capture_output=True,
                                  timeout=10, check=True).stdout
        self.assertIn(b'.debug_info', sections(original))
        self.assertIn(b'.debug_info', sections(symbols))
        self.assertNotIn(b'.debug_info', sections(stripped))
        self.assertTrue(split['supported'])
        self.assertEqual(info['build_id'], split['binary']['build_id'])
        self.assertEqual(info['build_id'], split['debug']['build_id'])
        self.assertEqual(split['binary']['debuglink'], {'file': symbols.name,
                         'crc32': f'{zlib.crc32(symbols.read_bytes()):08x}'})
        before = (stripped.read_bytes(), symbols.read_bytes())
        rejected = self.cli('split-debug', '--file', relative, '--output', stripped.name,
                            '--debug', symbols.name)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertEqual(before, (stripped.read_bytes(), symbols.read_bytes()))

    @unittest.skipUnless(platform.machine().lower() in ('x86_64', 'amd64'),
                         'i686 compile-only probe is only supported on an x86_64 host')
    def test_cross_compile_actual_i686_object_without_executing_target(self):
        run = self.json_report(self.cli('run', '--profile', 'profiling', '--mode', 'full',
                                        '--jobs', '2', '--target', 'probe', '--toolchain',
                                        'linux-cross', '--arch', 'i686'))
        path = self.build_path(run)
        elf = path.read_bytes()
        self.assertEqual(elf[4:6], b'\x01\x01')  # 32-bit little-endian
        self.assertEqual(int.from_bytes(elf[16:18], 'little'), 1)  # ET_REL, not runnable
        self.assertEqual(int.from_bytes(elf[18:20], 'little'), 3)  # EM_386
        inspected = self.json_report(self.cli('inspect', '--file', path.relative_to(self.root)))
        self.assertIn(sha(elf), json.dumps(inspected))
        self.assertEqual(run['rebuilt_objects'], 1)
        self.assertEqual(run['elf']['relocatable'], True)
        self.assertIn('-fno-omit-frame-pointer', run['make_vars']['CXXFLAGS'].split())
        self.assertIn('-m32', run['make_vars']['CXXFLAGS'].split())

    def test_ed25519_package_and_changed_payload_rejected(self):
        private, public = self.keypair()
        payload = self.root / 'receipt.txt'
        payload.write_bytes(b'local production fixture\n')
        plan = self.root / 'plan.json'
        plan.write_text(json.dumps({'version': '1.0.0', 'files': [payload.name]}))
        archive = self.good(self.cli('package', '--plan', plan.name, '--private-key', private.name))
        self.assertTrue(archive.startswith(b'\x1f\x8b'))
        self.assertEqual(archive, self.good(self.cli('package', '--plan', plan.name,
                                                    '--private-key', private.name)))
        path = self.root / 'package.tar.gz'
        path.write_bytes(archive)
        original = self.json_report(self.cli('verify', '--file', path.name, '--public-key', public.name))
        manifest = original.get('manifest', original)
        self.assertEqual(manifest['schema'], 'mossrail.build-package/v1')
        self.assertEqual(manifest['version'], '1.0.0')
        self.assertEqual(manifest['files'], [{'path': payload.name, 'bytes': len(payload.read_bytes()),
                                             'sha256': sha(payload.read_bytes()), 'mode': 0o644}])
        _, wrong_public = self.keypair('other')
        wrong_key = self.cli('verify', '--file', path.name, '--public-key', wrong_public.name)
        self.assertNotEqual(wrong_key.returncode, 0)
        self.assertEqual(wrong_key.stdout, b'')
        self.assertEqual(json.loads(wrong_key.stderr)['diagnostics'][0]['code'],
                         'MR_BUILD_PACKAGE_SIGNATURE')
        replaced = False
        out = io.BytesIO()
        with tarfile.open(fileobj=io.BytesIO(archive), mode='r:gz') as read:
            with gzip.GzipFile(fileobj=out, mode='wb', mtime=0) as compressed:
                with tarfile.open(fileobj=compressed, mode='w', format=tarfile.USTAR_FORMAT) as write:
                    for entry in read.getmembers():
                        body = read.extractfile(entry).read() if entry.isfile() else None
                        if body == payload.read_bytes():
                            body = body.replace(b'production', b'comparison')
                            self.assertEqual(len(body), entry.size)
                            replaced = True
                        write.addfile(entry, io.BytesIO(body) if body is not None else None)
                        self.assertFalse(entry.name.endswith(private.name))
        self.assertTrue(replaced)
        path.write_bytes(out.getvalue())
        rejected = self.cli('verify', '--file', path.name, '--public-key', public.name)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertEqual(rejected.stdout, b'')
        self.assertEqual(json.loads(rejected.stderr)['diagnostics'][0]['code'],
                         'MR_BUILD_PACKAGE_MANIFEST')
        self.assertEqual(payload.read_bytes(), b'local production fixture\n')


if __name__ == '__main__':
    unittest.main()
