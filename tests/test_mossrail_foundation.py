"""Verify product fundamentals through the actual provider-free CLI."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path(os.environ.get('MOSSRAIL_TEST_ENGINE',ROOT/'build/engine')).resolve()
PLAN='fixtures/foundation/principles.json'
def run(*args,root=ROOT,ok=True):
    p=subprocess.run([ROOT/'mossrail','--workspace',root,'--engine',ENGINE,'foundation','verify',*args],
           cwd=ROOT,capture_output=True,timeout=90,
           env={'PATH':'/usr/local/bin:/usr/bin:/bin','LC_ALL':'C.UTF-8','PYTHONDONTWRITEBYTECODE':'1','MESA_SHADER_CACHE_DISABLE':'true'})
    if ok:
        assert p.returncode==0,(p.returncode,p.stderr[:3000])
    return p

class Principles(unittest.TestCase):
    def test_complete_plan_actual_equivalence_and_project_custody(self):
        original={p:sha256((ROOT/p).read_bytes()).hexdigest() for p in
                  [PLAN,'core/render.cpp','tools/mossrail_agent.py','demos/portable/ronda-neon/project.json','demos/scene-visual/clareira.json']}
        report=json.loads(run('--plan',PLAN).stdout)
        self.assertTrue(report['core_unchanged'])
        c=report['cases'];self.assertEqual(len(c),7)
        self.assertTrue(c['baseline']['docs_synchronized'])
        self.assertTrue(c['baseline']['isolated_native_replay_equal'])
        self.assertEqual(9,c['baseline']['native_frames'])
        self.assertEqual(c['baseline']['actual_isolation']['network'],'seccomp-socket-deny')
        self.assertEqual(len(c['interfaces']['interfaces']),4)
        self.assertTrue(c['interfaces']['default_write_denied'])
        self.assertTrue(c['interfaces']['scene_unchanged'])
        self.assertTrue(c['compat']['equivalent'])
        self.assertTrue(all(r['goal'] for r in c['compat']['modes'].values()))
        self.assertEqual({200},{c['compat']['frames']})
        self.assertEqual(len({r['ecs_sha256'] for r in c['compat']['modes'].values()}),1)
        self.assertTrue(c['custody']['originals_unchanged'])
        self.assertEqual(c['custody']['unchanged_source_files'],17)
        self.assertTrue(c['custody']['engine_and_selected_core_sources_unchanged'])
        self.assertTrue(c['parallel']['serial_parallel_identical'])
        self.assertEqual(len(c['parallel']['jobs']),4)
        self.assertTrue(c['budget']['equivalent_projection'])
        self.assertGreater(c['budget']['saved_canonical_bytes'],0)
        self.assertTrue(c['build']['byte_for_byte'])
        self.assertTrue(c['build']['runs']['warm']['cache_hit'])
        self.assertEqual(c['build']['runs']['warm']['changed'],[])
        for p,digest in original.items():
            self.assertEqual(sha256((ROOT/p).read_bytes()).hexdigest(),digest,p)
        print('FOUNDATION_CASES',len(c),'PARITY_INTERFACES',len(c['interfaces']['interfaces']),
           'COMPAT_FRAMES',c['compat']['frames'],'PARALLEL_JOBS',len(c['parallel']['jobs']),
           'CUSTODY_UNCHANGED_FILES',c['custody']['unchanged_source_files'],
           'COMPACT_SAVED_BYTES',c['budget']['saved_canonical_bytes'])

    def test_reject_bad_plan_and_missing_part(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'plan.json'
            for spec,extra in [({'schema':'mossrail.foundation-plan/v1','cases':{'shell':{} }},()),
               ({'schema':'mossrail.foundation-plan/v1','cases':{'budget':{'nodes':4}}},('--part','baseline'))]:
                p.write_text(json.dumps(spec))
                r=run('--plan','plan.json',*extra,root=Path(tmp),ok=False)
                self.assertNotEqual(r.returncode,0)
                self.assertIn(b'MR_FOUNDATION_PLAN',r.stderr)
if __name__=='__main__':unittest.main(verbosity=2)
