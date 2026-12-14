"""Public CLI optimization comparisons over actual assets and bounded subsystems."""
import json
import os
from pathlib import Path
from hashlib import sha256
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
LAB='fixtures/optimization/lab.json'
ENV={**os.environ,'MESA_SHADER_CACHE_DISABLE':'true','PYTHONDONTWRITEBYTECODE':'1'}

def cli(*args,root=ROOT,ok=True):
    p=subprocess.run([ROOT/'mossrail','--workspace',root,'optimize','compare',*args],
                     cwd=ROOT,timeout=70,capture_output=True,env=ENV)
    if ok:
        assert p.returncode==0,(p.stdout,p.stderr)
    return p

class Optimize(unittest.TestCase):
    def test_01_compare_all_subsystems(self):
        p=cli('--plan',LAB)
        out=json.loads(p.stdout)
        c=out['cases']
        self.assertEqual(set(c),set('render stream media geometry schedule quality effects hlod precompile prune'.split()))
        r=c['render']
        self.assertTrue(r['pixels_equal'])
        self.assertEqual([r['baseline']['command_records_created'],r['optimized']['command_records_reserved']],[4320,40])
        self.assertEqual([r['baseline']['per_instance_raster_calls'],r['optimized']['gles_draw_calls']],[138,4])
        self.assertFalse(any(f['optimized_commands']>f['base_commands'] for f in r['frames']))
        self.assertEqual(c['stream']['baseline']['reads'],9)
        self.assertEqual(c['stream']['optimized']['reads'],4)
        self.assertGreater(c['stream']['optimized']['prefetch_used'],0)
        self.assertTrue(c['geometry']['mesh']['exact_roundtrip'])
        self.assertTrue(c['geometry']['animation']['exact_roundtrip'])
        self.assertTrue(all(c['schedule']['invariants'].values()))
        self.assertFalse(c['schedule']['external_network_used'])
        self.assertTrue(c['effects']['particles']['protected_contacts_equal'])
        self.assertEqual(c['effects']['particles']['optimized_live_steps'],94)
        self.assertEqual(c['effects']['hud']['optimized_compiles'],3)
        self.assertTrue(c['hlod']['pixels_equal'])
        self.assertGreater(c['hlod']['base_raster_work'],c['hlod']['optimized_raster_work'])
        q=c['quality']['pixel_evidence']
        self.assertTrue(q['direct'])
        self.assertEqual([q['frames'][1][x]['direct_raster_pixels'] for x in ('baseline','adaptive')],[29968,16857])
        self.assertEqual(q['frames'][-1]['changed_present_pixels'],0)
        self.assertTrue(c['precompile']['artifact_equal'])
        self.assertTrue(c['precompile']['optimized']['cache_hit'])
        self.assertFalse(c['precompile']['optimized']['changed'])
        self.assertEqual(c['prune']['savings']['files'],2)
        self.assertGreater(c['prune']['savings']['bytes'],0)
        self.assertEqual(c['prune']['staged'],None)
        self.assertGreaterEqual(len(out['recommendations']),7)
        print('OPT_CASES',len(c),'SPRITES',138,4,'READS',9,4,'SLOTS',4320,40,
              'HLOD_COMMANDS',c['hlod']['base_commands'],c['hlod']['optimized_commands_with_proxy'],
              'HLOD_RASTER',c['hlod']['base_raster_work'],c['hlod']['optimized_raster_work'],
              'PARTICLES',c['effects']['particles']['baseline_live_steps'],94,'HUD',8,3,
              'PACKAGE_BYTES_SAVED',c['prune']['savings']['bytes'])

    def test_02_stream_used_invalid_pin_missing_unused_and_budget(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            byte_path=folder/'verified.dat';byte_path.write_bytes(b'sample')
            pin=sha256(b'sample').hexdigest()
            case={'assets':[{'id':'data','path':'verified.dat','sha256':pin},
                            {'id':'unused','path':'missing.dat','sha256':'0'*64}],
                  'sequence':['data','data','data'],'budget_bytes':6,'prefetch':2}
            job={'schema':'mossrail.optimization-plan/v1','cases':{'stream':case}}
            def do(ok=True):
                (folder/'plan.json').write_text(json.dumps(job))
                return cli('--plan','plan.json','--part','stream',root=folder,ok=ok)
            a=json.loads(do().stdout)['cases']['stream']
            self.assertEqual(a['optimized']['reads'],1)
            case.update(budget_bytes=1,prefetch=0)
            b=json.loads(do().stdout)['cases']['stream']
            self.assertEqual(b['optimized']['reads'],3)
            self.assertEqual(a['trace_sha256'],b['trace_sha256'])
            case['assets'][0]['sha256']='0'*64
            err=do(False);self.assertNotEqual(err.returncode,0)
            self.assertIn(b'MR_OPTIMIZE_STREAM_PIN',err.stderr)
            case['sequence']=['unused']
            err=do(False);self.assertNotEqual(err.returncode,0)
            self.assertIn(b'MR_OPTIMIZE_STREAM_PATH',err.stderr)
            self.assertEqual(byte_path.read_bytes(),b'sample')

    def test_03_output_mode_read_only_and_invalid_plan(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            job={'schema':'mossrail.optimization-plan/v1','cases':{'prune':{'output':'forbidden'}}}
            (folder/'plan.json').write_text(json.dumps(job))
            p=cli('--plan','plan.json',root=folder,ok=False)
            self.assertNotEqual(p.returncode,0)
            self.assertIn(b'MR_OPTIMIZE_PLAN',p.stderr)
            self.assertFalse((folder/'forbidden').exists())
            p=cli('--plan','plan.json','--part','media',root=folder,ok=False)
            self.assertNotEqual(p.returncode,0)

if __name__=='__main__':
    unittest.main(verbosity=2)
