"""Verify two builds on the same logical CPU with one local stress experiment."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_studio_perf import budget_rows

def test(args):
    if args.verified_run:return json.loads(args.verified_run.read_bytes())
    with tempfile.TemporaryDirectory(prefix='mossrail-perf-reference-') as temp:
        cwd=Path(temp)
        inputs=[('core/render.cpp','core/render.o'),('graphics/renderer.cpp','graphics/renderer.o')]
        rebuilt={}
        for src,obj in inputs:
            x=cwd/Path(obj).name
            subprocess.run(['g++','-I.','-isystem','third_party','-std=c++20','-DNDEBUG','-O0',
                            '-c',src,'-o',str(x)],cwd=ROOT,check=True,capture_output=True,timeout=45)
            rebuilt[obj]=x
        sources=sorted(s.relative_to(ROOT) for prefix in ('audio','author','cli','core','game','graphics','navigation',
                       'parsers','physics','templates') for s in (ROOT/prefix).glob('*.cpp'))
        objects=[str(rebuilt.get(str(src.with_suffix('.o')),ROOT/'build'/src.with_suffix('.o'))) for src in sources]
        ref=cwd/'engine-reference'
        subprocess.run(['g++','-static','-o',str(ref),*objects,'-lz'],cwd=ROOT,check=True,capture_output=True,timeout=30)
        fp=hashlib.sha256(ref.read_bytes()).hexdigest()
        return json.loads(subprocess.run([sys.executable,'tools/mossrail_studio_perf.py','--job',
                          'fixtures/studio-grade/performance/ronda-perf.json','--reference-engine',str(ref),'--reference-sha256',fp],
                          cwd=ROOT,check=True,capture_output=True,timeout=60).stdout)
def main():
    p=argparse.ArgumentParser();p.add_argument('--verified-run',type=Path);p.add_argument('--evidence',type=Path);a=p.parse_args();r=test(a)
    assert r['pass'] and r['same_simulation'] and r['same_native_screenshot']
    assert r['reference_build_sha256']!=r['candidate_build_sha256']
    for name in ('reference','candidate','stress'):
        q=r[name]['frame'];assert q['p50_ns']<=q['p95_ns']<=q['p99_ns']
        assert r[name]['measured_frames']==228 and r[name]['frame_pacing']['p99_ns']>=q['p50_ns']
    assert r['stress']['disk_output_bytes']>r['candidate']['disk_output_bytes'] and r['streaming']['saved_bytes']>0
    assert r['adaptive']['transitions'][0]['to']=='native' and r['adaptive']['saved']['pixels']>0
    assert r['software_gl']['workload_verified'] and r['software_gl']['vram_bytes'] is None
    s=r['candidate']['frame']['p95_ns']
    denied=budget_rows({'cpu_p95_ns':max(1,s-1),'hardware_vram_bytes':1},{'cpu_p95_ns':s,'hardware_vram_bytes':None})
    assert {q['status'] for q in denied}=={'fail','unmeasured'}
    if a.evidence:a.evidence.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'verified':True,'scene':'ronda-neon','frames_per_build':228,'p95_ns':s,
                      'p99_ns':r['candidate']['frame']['p99_ns'],'stress_p95_ns':r['stress']['frame']['p95_ns'],
                      'reference_p95_ns':r['reference']['frame']['p95_ns'],'same_scene_and_telemetry':True,
                      'physical_gpu_measured':False,'pinned_cpu':r['hardware']['pinned_logical_cpu']}))
if __name__=='__main__':main()
