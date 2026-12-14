"""Verify one real matrix and counterexample against the release policy."""
import argparse
from datetime import date,timedelta
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_studio_qa import GATES,triage

def main():
    p=argparse.ArgumentParser();p.add_argument('--verified-run',type=Path);p.add_argument('--evidence',type=Path);a=p.parse_args()
    cmd=[sys.executable,'tools/mossrail_studio_qa.py']
    full=json.loads(a.verified_run.read_bytes()) if a.verified_run else json.loads(
        subprocess.run(cmd,cwd=ROOT,capture_output=True,check=True,timeout=160).stdout)
    assert full['approved'] and not full['issues'] and all(g['status']=='pass' for g in full['gates'])
    soak=next(x for x in full['gates'] if x['id']=='soak')
    assert soak['detail']['frames']==2400 and soak['detail']['goal_ticks']==[178]
    net=next(x for x in full['gates'] if x['id']=='network')
    assert net['detail']['passed'] and net['detail']['network']['mean_latency']==1
    expires=str(date.today()+timedelta(days=1))
    exception={'case':'soak','reviewer':'QA reviewer','reason':'Trial only; approved exception not allowed for critical.',
               'expires':expires}
    with tempfile.TemporaryDirectory(prefix='studio-qa-acceptance-') as td:
        f=Path(td)/'exceptions.json';f.write_text(json.dumps([exception]))
        q=subprocess.run(cmd+['--case','soak','--negative-fixture','--exceptions',str(f)],
                         cwd=ROOT,capture_output=True,timeout=40)
    assert q.returncode==3,q.stderr
    failure=json.loads(q.stdout)
    assert not failure['approved'] and failure['engine_sha256']==full['engine_sha256']
    assert failure['gates'][0]['detail']['invariants_failed']==['goal-must-occur-exactly-once']
    assert failure['issues'][0]['blocks_approval'] and not failure['issues'][0]['exception_applied']
    rows=[{'id':k,'severity':v[0],'status':'fail' if k=='visual' else 'pass'} for k,v in GATES.items()]
    x={**exception,'case':'visual','reason':'Simulated documented exception for a noncritical visual issue.'}
    assert triage(rows,[x],today=date.today(),scope='release')['approved']
    assert not triage(rows,[x],today=date.today()+timedelta(days=2),scope='release')['approved']
    if a.evidence:
        a.evidence.mkdir(parents=True,exist_ok=True)
        for name,doc in [('matrix-pass',full),('critical-negative',failure)]:
            (a.evidence/(name+'.json')).write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'verified':True,'passed_disciplines':len(full['gates']),'native_soak_ticks':2400,
                      'critical_ignored_exception':True,'probed_exception_expiry':True,'engine_sha256':full['engine_sha256']}))
if __name__=='__main__':main()
