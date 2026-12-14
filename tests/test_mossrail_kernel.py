"""The native entrypoint drives the actual scene; standalone subsystems are compiled."""
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path(os.environ.get('MOSSRAIL_TEST_ENGINE',ROOT/'build/engine')).resolve()
PROJECT='demos/portable/ronda-neon/project.json'
CONTROLS='demos/portable/ronda-neon/input.json'
def run(s,ok=True):
    p=subprocess.run([ROOT/'mossrail','--engine',ENGINE,'kernel','replay','--project',PROJECT,
                      '--schedule',s,'--input',CONTROLS],cwd=ROOT,capture_output=True,timeout=50)
    if ok: assert p.returncode==0,p.stderr
    return p

class Kernel(unittest.TestCase):
    def test_ronda_200_exact_legacy_scene(self):
        r=run('fixtures/kernel/ronda-200.json')
        kernel=json.loads(r.stdout)['kernel']
        self.assertEqual(kernel['scene_ticks'],200)
        self.assertTrue(kernel['scene_state']['goal'])
        self.assertEqual(len(kernel['events']),200)
        self.assertEqual([e['ticket'] for e in kernel['events']],list(range(1,201)))
        self.assertTrue(kernel['scene_checkpoint_roundtrip'])
        self.assertTrue(kernel['invalid_registry_preserved'])
        self.assertTrue(kernel['memory']['scalar_reference_equal'])
        self.assertEqual(kernel['memory']['pool_live'],0)
        self.assertEqual(kernel['resources']['last_revision'],3)
        self.assertTrue(kernel['resources']['stale_rejected'] and kernel['resources']['failure_preserved'])
        self.assertEqual(len(kernel['modules']),7)
        with tempfile.TemporaryDirectory() as d:
            subprocess.run([ENGINE,'--project',ROOT/PROJECT,'--input',ROOT/CONTROLS,'--frames','200','--headless','1',
                            '--out',d],capture_output=True,check=True,timeout=30)
            legacy=json.loads((Path(d)/'telemetry.json').read_bytes())
        self.assertEqual(kernel['scene_state'],legacy['frames'][-1])
        self.assertEqual(run('fixtures/kernel/ronda-200.json').stdout,r.stdout)
        print('KERNEL',kernel['scene_ticks'],'GOAL',kernel['scene_state']['goal'],'RELOADS',len(kernel['resources']['publications']),
              'SIMD',kernel['memory']['simd_backend'],kernel['memory']['vector_elements'])

    def test_independent_pause_catchup_modules_rejected(self):
        p='fixtures/kernel/adaptive.json'
        r=json.loads(run(p).stdout)['kernel']['trace']
        self.assertEqual([f['simulation_steps'] for f in r],[0,1,0,3,0])
        self.assertEqual([f['presentation_ns'] for f in r],[15000000,15000000,45000000,195000000,195000000])
        self.assertEqual(r[3]['fixed']['input_clamped_ns'],150000000)
        self.assertEqual(r[3]['fixed']['dropped_ns'],100000002)
        self.assertEqual(r[2]['live_resource_bytes'],13)
        with tempfile.NamedTemporaryFile(dir=ROOT,prefix='tmp-kernel-',suffix='.json',mode='w+') as tmp:
            bad=json.loads((ROOT/p).read_bytes())
            bad['modules'].remove('resources')
            json.dump(bad,tmp);tmp.flush()
            q=run(Path(tmp.name).name,ok=False)
            self.assertNotEqual(q.returncode,0)
            self.assertIn(b'MR_KERNEL_MODULE',q.stderr)

    def test_native_subsystems_and_scalar_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            for path,more in [('tests/kernel_clock.cpp',[]),('tests/kernel_memory.cpp',[]),
                              ('tests/kernel_memory.cpp',['-U__SSE2__']),('tests/test_kernel_resources.cpp',[]),
                              ('tests/kernel_jobs.cpp',[])]:
                out=Path(d)/'module'
                subprocess.run(['g++','-std=c++20','-O2','-Wall','-Wextra','-Werror','-pedantic','-pthread','-I.',
                                *more,path,'-o',out],cwd=ROOT,capture_output=True,timeout=30,check=True)
                subprocess.run([out],cwd=ROOT,capture_output=True,timeout=15,check=True)

    @unittest.skipUnless(os.environ.get('KERNEL_ARM_CLANG'),'Install the optional trusted Clang to compile ARM64 proof.')
    def test_arm64_freestanding_actual_neon_opcode(self):
        with tempfile.TemporaryDirectory() as d:
            q=Path(d); clang=os.environ['KERNEL_ARM_CLANG']
            base=[clang,'--target=aarch64-linux-gnu','-O2','-std=c++20','-ffreestanding','-I.','tests/kernel_simd_aarch64.cpp']
            for mode,name in [('-S','probe.s'),('-c','probe.o')]:
                subprocess.run([*base,mode,'-o',q/name],cwd=ROOT,capture_output=True,check=True,timeout=20)
            self.assertIn('sqadd',(q/'probe.s').read_text())
            elf=(q/'probe.o').read_bytes()
            self.assertEqual(elf[:6],b'\x7fELF\x02\x01')
            self.assertEqual(struct.unpack_from('<HH',elf,16),(1,183))
            print('ARM64 NEON aarch64 ELF relocatable with sqadd (compile-only)')

if __name__=='__main__':unittest.main(verbosity=2)
