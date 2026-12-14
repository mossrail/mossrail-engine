"""Run the Studio QA matrix on a pinned local build, then triage release blockers."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from mossrail_document import decode,encode,sha
from mossrail_sim_network import deliver

ROOT=Path(__file__).resolve().parents[1]
ENGINE=ROOT/'build/engine'
DEMO=ROOT/'demos/portable/ronda-neon-gerador'
GATES={
 'visual':('high','python','tests/test_mossrail_visual_diff.py'),
 'audio':('high','python','tests/acceptance_studio_mix.py'),
 'narrative':('high','python','tests/acceptance_studio_narrative.py'),
 'physics':('critical','python','tests/rigid2d.py','build/engine'),
 'network':('high',),
 'saves':('critical','python','tests/test_mossrail_gameplay_save_gate.py'),
 'accessibility':('high','node','tests/test_portable_accessibility_prefs.cjs'),
 'localization':('high','python','tests/localization_cli.py','build/engine'),
 'soak':('critical',),
}
TIMEOUT=36
def need(r,msg):
    if not r:raise ValueError(msg)
def pinned(file):
    with file.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def replay_path(frames, *, idle=False, network=False):
    with tempfile.TemporaryDirectory(prefix='mossrail-qa-') as td:
        p=Path(td);script=p/'control.json';trace=p/'output'
        route=decode((DEMO/'input.json').read_bytes());nets=None
        if idle:route={'events':[{'frame':0,'keys':[]}]}
        if network:
            route,nets=deliver(route['events'],frames,64,'ronda',
                               {'latency':1,'jitter':0,'loss_ppm':0})
            need(nets['delivered']==nets['sent'] and nets['mean_latency']==1,'Simulated input transport invariant failed.')
        script.write_bytes(encode(route))
        subprocess.run([str(ENGINE),'--project',str(DEMO/'project.json'),'--frames',str(frames),
                        '--input',str(script),'--headless','1','--out',str(trace)],
                       cwd=ROOT,stdin=subprocess.DEVNULL,capture_output=True,check=True,timeout=TIMEOUT)
        b=(trace/'telemetry.json').read_bytes();n=decode(b);rows=n['frames']
        events=[r['frame'] for r in rows if any(e['type']=='goal' for e in r['events'])]
        denials=[]
        if len(events)!=1:denials.append('goal-must-occur-exactly-once')
        if len(rows)!=frames or any(r['frame']!=i for i,r in enumerate(rows)):denials.append('complete-consecutive-ticks')
        if any(r['warnings'] for r in rows):denials.append('no-runtime-warnings')
        if events and not all(r['goal'] for r in rows[events[0]:]):denials.append('goal-must-stay-latched')
        return {'passed':not denials,'invariants_failed':denials,
                'frames':len(rows),'goal_ticks':events,'telemetry_sha256':sha(b),
                'network':None if nets is None else {k:nets[k] for k in ('sent','delivered','mean_latency')}}
def gate(k,idle=False):
    severity,*args=GATES[k];row={'id':k,'severity':severity}
    try:
        if not args:
            detail=replay_path(2400 if k=='soak' else 240,idle=idle,network=k=='network')
            return {**row,'status':'pass' if detail['passed'] else 'fail','detail':detail,
                    'argv_label':'native deterministic replay'}
        cmd=[sys.executable,*args[1:]] if args[0]=='python' else args
        with tempfile.TemporaryFile() as f:
            q=subprocess.run(cmd,cwd=ROOT,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,timeout=TIMEOUT,
                             env={**os.environ,'PYTHONUNBUFFERED':'1'})
            n=f.tell();f.seek(0);h=hashlib.file_digest(f,'sha256').hexdigest()
            f.seek(max(0,n-1200));tail=f.read().decode('utf8',errors='replace')
        return {**row,'status':'pass' if q.returncode==0 else 'fail','argv_label':' '.join(args),
                'exit_code':q.returncode,'log_sha256':h,'log_bytes':n,**({'log_tail':tail} if q.returncode else {})}
    except (ValueError,OSError,subprocess.SubprocessError) as e:
        return {**row,'status':'blocked','detail':{'code':type(e).__name__,'message':str(e)[:400]}}
def triage(rows,exceptions,*,today,scope):
    need(type(exceptions) is list and len(exceptions)<=20,'Invalid exceptions register.')
    by={}
    for x in exceptions:
        need(type(x) is dict and set(x)=={'case','reviewer','reason','expires'} and x['case'] in GATES
             and x['case'] not in by and all(type(x[k]) is str and 4<=len(x[k])<=280 for k in ('reason','reviewer')),
             'Malformed or duplicate exception.')
        expiry=date.fromisoformat(x['expires'])
        by[x['case']]={**x,'active':expiry>=today}
    issues=[]
    for r in rows:
        if r['status']=='pass':continue
        x=by.get(r['id']);waived=bool(x and x['active'] and r['severity']!='critical' and r['status']=='fail')
        issues.append({'case':r['id'],'severity':r['severity'],'status':r['status'],
                       'blocks_approval':not waived,'exception':x,'exception_applied':waived})
    return {'approved':scope=='release' and set(GATES)=={r['id'] for r in rows}
            and not any(x['blocks_approval'] for x in issues),
            'issues':issues,'exception_register':list(by.values()),'case_scope':scope}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--exceptions',type=Path)
    p.add_argument('--case',action='append',choices=GATES);p.add_argument('--negative-fixture',action='store_true')
    p.add_argument('--report-only',action='store_true');a=p.parse_args()
    try:
        errors=[]
        if a.exceptions:
            with a.exceptions.open('rb') as f:
                raw=f.read(32769);need(len(raw)<=32768,'Exceptions register too large.')
                errors=decode(raw)
        before=pinned(ENGINE);cases=list(dict.fromkeys(a.case or GATES));mode='probe' if a.case or a.negative_fixture else 'release'
        need(not a.negative_fixture or cases==['soak'],'The isolated negative fixture requires --case soak.')
        with ThreadPoolExecutor(max_workers=3) as pool:
            rows=list(pool.map(lambda k:gate(k,idle=a.negative_fixture),cases))
        need(before==pinned(ENGINE),'Engine binary changed during QA.')
        r={'schema':'mossrail.studio-qa/v1','engine_sha256':before,'gates':rows,
           **triage(rows,errors,today=date.today(),scope=mode)}
        sys.stdout.buffer.write(encode(r))
        if not a.report_only and not r['approved']:return 3
        return 0
    except (OSError,ValueError,TypeError,KeyError) as e:
        p.exit(2,encode({'code':'MR_STUDIO_QA_INVALID','message':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
