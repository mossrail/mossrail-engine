from pathlib import Path
import json
import os
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def cli(check):
    plan = {'schema': 'mossrail.architecture-plan/v1', 'checks': {'contracts': check}}
    with tempfile.NamedTemporaryFile(mode='w', dir=ROOT, prefix='tmp-contract-', suffix='.json') as f:
        json.dump(plan, f)
        f.flush()
        return subprocess.run([str(ROOT / 'mossrail'), '--workspace', str(ROOT), 'architecture', 'verify',
                               '--plan', Path(f.name).name, '--part', 'contracts'], cwd=ROOT,
                              capture_output=True, timeout=25, env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})


class ArchitectureContracts(unittest.TestCase):
    def test_api_registries_and_data_extension(self):
        p = cli({'extension_plan': 'fixtures/reusable-components/beacon.json',
                 'methods': ['scene.apply', 'scene.revert'], 'components': ['custom.beacon', 'dialog'],
                 'modules': ['plugins', 'sdk'], 'tools': ['ui']})
        self.assertEqual(p.returncode, 0, p.stderr)
        r = json.loads(p.stdout)['checks']['contracts']['result']
        self.assertTrue(r['ok'])
        self.assertEqual(r['methods']['scene.apply']['mcp_read_only'], 'scene_plan')
        self.assertIsNone(r['methods']['scene.revert']['mcp_read_only'])
        self.assertEqual(r['modules']['plugins']['maturity'], 'reserved')
        self.assertEqual(r['specialized_tools']['ui']['format'], 'html')
        self.assertEqual(r['components']['custom.beacon']['family'], 'custom')
        self.assertIn('docs/AGENT-SURFACE.md', r['file_sha256'])
        self.assertIn('schemas/agent-scene-operations.schema.json', r['file_sha256'])

    def test_unknown_selector_fails_closed(self):
        p = cli({'methods': ['unknown.method']})
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(json.loads(p.stderr)['diagnostics'][0]['code'], 'MR_ARCH_CONTRACT')


if __name__ == '__main__':
    unittest.main()
