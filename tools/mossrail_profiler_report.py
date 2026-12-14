"""Summarize measured scope walls, timeline and folded exclusive time."""
from collections import Counter, defaultdict
import re
from mossrail_document import Fault

FIELDS={'phase','tick','start_ns','duration_ns','thread'}
LIMIT=2**63-1
NAME=re.compile(r'[A-Za-z][A-Za-z0-9_.:/-]{0,63}\Z')

def need(ok,msg):
    if not ok:
        raise Fault('MR_PROFILER_REPORT',msg)

def whole(x,lo=0,hi=LIMIT):
    return type(x) is int and lo<=x<=hi

def name(x):
    return type(x) is str and NAME.fullmatch(x) is not None

def stats(values):
    ordered=sorted(values);n=len(ordered)
    return {'count':n,'p50_ns':ordered[(n*50+99)//100-1] if n else None,
            'p95_ns':ordered[(n*95+99)//100-1] if n else None,'max_ns':ordered[-1] if n else None}

def budget_report(budgets,baseline,frame_report,values):
    config={'max_p95_ns':None,'max_regression_ppm':None}
    if budgets is not None:
        need(type(budgets) is dict and budgets.keys()<=config.keys() and
             all(v is None or whole(v) for v in budgets.values()),'Invalid profiler budgets.')
        config.update(budgets)
    previous=None
    if baseline is not None:
        need(type(baseline) is dict and type(baseline.get('frames')) is dict and
             whole(baseline['frames'].get('p95_ns')),'Baseline lacks a valid frame p95.')
        previous=baseline['frames']['p95_ns']
    now=frame_report['p95_ns']
    changed=(0 if previous==0 and now==0 else None) if not previous else ((now-previous)*1_000_000+previous-1)//previous
    checks=[]
    for key,value in [('max_p95_ns',now),('max_regression_ppm',changed)]:
        cap=config[key]
        if cap is not None:
            checks.append({'id':key,'limit':cap,'observed':value,'passed':value is not None and value<=cap})
    cap=config['max_p95_ns']
    return {'passed':all(x['passed'] for x in checks),'checks':checks,'prior_p95_ns':previous,
            'regression_ppm':changed,'frames_over_p95_limit':sum(x>cap for x in values) if cap is not None else None}

def analyse(events,frames,budgets=None,baseline=None):
    need(whole(frames,1,3600) and type(events) is list and frames<=len(events)<=65536,
         'Invalid bounded profiler capture length.')
    rows=[];by_thread=defaultdict(list);frame_spans={}
    for row in events:
        need(type(row) is dict and set(row)==FIELDS and name(row['phase']) and whole(row['tick'],-1,frames-1)
             and whole(row['start_ns']) and whole(row['duration_ns'],0,LIMIT-row['start_ns'])
             and (name(row['thread']) or whole(row['thread'],0,2**31-1)),'Invalid scope.')
        phase,tick,start,dur,tid=(row[k] for k in ('phase','tick','start_ns','duration_ns','thread'))
        end=start+dur
        idx=len(rows);rows.append((phase,tick,start,end,tid));by_thread[tid].append(idx)
        if phase=='frame':
            need(tick>=0 and tick not in frame_spans,'Duplicate or invalid frame scope.')
            frame_spans[tick]=(start,end)
    need(len(frame_spans)==frames,'Native capture lacks one scope per frame.')
    ordered=[frame_spans[i] for i in range(frames)]
    need(all(a[1]<=b[0] for a,b in zip(ordered,ordered[1:])),'Native frame spans overlap or reorder.')
    times=[b-a for a,b in ordered];span=ordered[-1][1]-ordered[0][0]
    f={**stats(times),'wall_ns':span,'rate_milli':frames*10**12//span if span else None,
       'pacing':stats([b[0]-a[0] for a,b in zip(ordered,ordered[1:])])}
    zero=min(row[2] for row in rows)
    tids={k:i+1 for i,k in enumerate(sorted(by_thread,key=lambda k:(type(k).__name__,k)))}
    direct=[0]*len(rows);parent=[None]*len(rows);ties=0
    def order(i):
        return rows[i][2],-rows[i][3],rows[i][0]!='frame',-i
    for indexes in by_thread.values():
        stack=[]
        for i in sorted(indexes,key=order):
            phase,tick,start,end,_=rows[i]
            while stack and start>=rows[stack[-1]][3]:
                stack.pop()
            if stack:
                p=stack[-1];_,_,a,b,_=rows[p]
                need(end<=b,'Profiler scopes overlap without full containment on one thread.')
                ties+=int((start,end)==(a,b))
                parent[i]=p
                direct[p]+=end-start
            stack.append(i)
            need(len(stack)<=48,'Profiler scope nesting limit exceeded.')
    elapsed=defaultdict(list);own=Counter();folded=Counter();paths={};timeline=[]
    for i in sorted(range(len(rows)),key=order):
        phase,tick,start,end,tid=rows[i]
        dur=end-start;self_ns=dur-direct[i]
        need(self_ns>=0,'Profiler self time cannot be negative.')
        path=(*paths.get(parent[i],()),phase);paths[i]=path
        elapsed[phase].append(dur);own[phase]+=self_ns
        if self_ns:
            folded[';'.join(path)]+=self_ns
        timeline.append({'name':phase,'cat':'scope','ph':'X','pid':1,'tid':tids[tid],
                         'ts':(start-zero)/1000,'dur':dur/1000,'args':{'tick':tick}})
    return {'frames':f,'phases':{k:{**stats(v),'inclusive_ns':sum(v),'self_ns':own[k]} for k,v in sorted(elapsed.items())},
            'trace':{'traceEvents':timeline,'displayTimeUnit':'ms'},
            'threads':[{'id':i,'thread':k} for k,i in tids.items()],
            'folded':''.join(f'{k} {v}\n' for k,v in sorted(folded.items())),
            'flame_unit':'ns','ambiguous_equal_intervals':ties,'budget':budget_report(budgets,baseline,f,times)}
