"""Prove provider-free project custody and execution without changing engine sources."""
from hashlib import sha256
import importlib
from pathlib import Path
import subprocess
import sys

from mossrail_build_identity import file_identity,fingerprint
from mossrail_document import decode,encode,fail
from mossrail_bounded_engine import run_engine,RunnerError

ROOT=Path(__file__).resolve().parents[1]
PARTS=('interfaces','compat','custody','parallel','budget','build','baseline')

def need(ok,msg):
    if not ok:fail('MR_FOUNDATION_PLAN',msg)

def baseline(root,s):
    need(s=={'schema':'mossrail.foundation-baseline/v1'},'Expected fixed baseline check.')
    pin=file_identity(root.engine)['sha256']
    try:
        a=run_engine(root.engine,pin,'runtime-check')
        b=run_engine(root.engine,pin,'runtime-check')
    except RunnerError as e:
        fail(e.code,str(e))
    need(a==b and type(a['result']) is list and bool(a['result'])
         and a['isolation']['inherited_environment'] is False
         and a['isolation']['network']=='seccomp-socket-deny','Pinned native base did not pass isolation or determinism.')
    docs=subprocess.run([sys.executable,ROOT/'tools/mossrail_docs_index.py','--check'],
                        cwd=ROOT,capture_output=True,timeout=18,
                        env={'PATH':'/usr/local/bin:/usr/bin:/bin','LC_ALL':'C.UTF-8','PYTHONDONTWRITEBYTECODE':'1'})
    need(docs.returncode==0 and not docs.stderr,'Documentation sync check failed.')
    index,_=root.read('docs/agent-docs.v1.json',1024*1024)
    return {'schema':'mossrail.foundation-baseline-report/v1','isolated_native_replay_equal':True,
            'native_frames':len(a['result']),'native_report_sha256':sha256(encode(a['result'])).hexdigest(),
            'engine_sha256':pin,'actual_isolation':a['isolation'],'docs_index_sha256':sha256(index).hexdigest(),
            'docs_synchronized':True}

def run(root,plan,part=None):
    raw,_=root.read(plan,512*1024)
    d=decode(raw)
    need(type(d) is dict and d.keys()=={'schema','cases'} and d['schema']=='mossrail.foundation-plan/v1'
         and type(d['cases']) is dict and bool(d['cases']) and set(d['cases'])<=set(PARTS),'Expected a typed foundations plan.')
    inputs=d['cases']
    need(part is None or part in inputs,'Selected foundation case not in the plan.')
    before=fingerprint(ROOT)
    engine=file_identity(root.engine)
    records={}
    for k in PARTS:
        if k not in inputs or part is not None and k!=part:continue
        options=inputs[k]
        need(type(options) is dict,'A foundations case must be a typed object.')
        out=baseline(root,options) if k=='baseline' else importlib.import_module('mossrail_foundation_'+k).run(root.path if k=='build' else root,options)
        need(type(out) is dict and isinstance(out.get('schema'),str),'Unexpected foundation result.')
        records[k]=out
    need(before==fingerprint(ROOT) and engine==file_identity(root.engine),'Core engine sources or binary changed during verification.')
    need(raw==root.read(plan,512*1024)[0],'Plan changed during verification.')
    return {'schema':'mossrail.foundation-report/v1','scope':'provider-free controlled local product paths',
            'plan_sha256':sha256(raw).hexdigest(),'core_unchanged':True,'native_source':before,
            'engine_sha256':engine['sha256'],'cases':records}
