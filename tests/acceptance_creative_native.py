import argparse,concurrent.futures,importlib.metadata,json,os,subprocess,sys,tempfile,time
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_creative_native import repair
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);p.add_argument('--registry',action='store_true');a=p.parse_args()
catalog=json.loads((ROOT/'docs/CREATIVE-MODULES.json').read_text())
assert catalog['first_party_license']=='MIT' and (ROOT/'LICENSE').read_text().startswith('MIT License')
notices={}
for k,(license,where) in catalog['dependency_notices'].items():
    kind,n=where.split(':')
    if kind=='pypi':
        m=importlib.metadata.metadata(n);assert m.get('License') or m.get('License-Expression')
        notices[k]={'version':m['Version'],'family':license}
    else:
        f=Path('/usr/share/doc')/n/'copyright';text=f.read_text()
        assert len(text)>180
        notices[k]={'family':license,'notice':n+'/copyright'}
rng=np.random.default_rng(1948)
with tempfile.TemporaryDirectory() as t:
    td=Path(t);lib=td/'rgba.so'
    subprocess.run(['g++','-O3','-std=c++20','-pthread','-shared','-fPIC',str(ROOT/'tools/creative-studio/native/rgba_jobs.cpp'),'-o',str(lib)],check=True)
    N=160
    for k in range(N):
        n=[0,1,7,8,9,8193][k] if k<6 else int(rng.integers(1,1500))
        x,y,m=[rng.integers(0,2**32,n,dtype=np.uint32) for _ in range(3)];m[::3]=0
        result,diff,_=repair(x,y,m)
        assert np.array_equal(result[m==0],x[m==0]) and np.array_equal(result[m!=0],y[m!=0])
        for args in ({'workers':1,'scalar':True},{'workers':4}):
            out,D,backend=repair(x,y,m,lib,**args)
            assert np.array_equal(out,result) and np.array_equal(D,diff)
    x,y,m=[rng.integers(0,2**32,2**21,dtype=np.uint32) for _ in range(3)];m[::2]=0
    bench={}
    for k,v in {'fallback':{},'scalar':{'library':lib,'scalar':True},'jobs':{'library':lib,'workers':4}}.items():
        samples=[]
        for _ in range(5):
            now=time.perf_counter();r,d,b=repair(x,y,m,**v);samples.append((time.perf_counter()-now)*1000)
        bench[k]={'median_ms':float(np.median(samples)),'backend':b}
    gpu=json.loads(subprocess.check_output(['node',str(ROOT/'tests/acceptance_creative_native_ui.cjs')],text=True))
    env={**os.environ,'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'}
    def proof(value):
        path,take=value;ev=td/(Path(path).stem+'.json')
        m=time.perf_counter();cmd=[sys.executable,str(ROOT/path),'--evidence',str(ev)]
        cp=subprocess.run(cmd,env=env,capture_output=True,text=True,timeout=95,cwd=ROOT)
        assert cp.returncode==0 and ev.exists(),(path,cp.stdout[-800:],cp.stderr[-800:])
        return path,{'wall_ms':round((time.perf_counter()-m)*1000,1),'sections':take}
    samples={}
    for k,m in catalog['modules'].items():
        assert (ROOT/m['source']).is_file() and (ROOT/m['test']).is_file() and all(d in notices for d in m['dependencies'])
        samples.setdefault(m['test'],[]).append(k)
    measured=dict(concurrent.futures.ThreadPoolExecutor(max_workers=3).map(proof,samples.items())) if a.registry else {}
    report={'section':148,'module_count':len(catalog['modules']),'license_notices':notices,'module_case_runs':measured,
      'property_fuzz_cases':N,'native_kernel_benchmark':bench,'gpu_integer_kernel':gpu,
      'scope':'software WebGL, CPU SIMD if available; no proprietary editor dependency or GPU parity claim for every tool'}
a.evidence.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
