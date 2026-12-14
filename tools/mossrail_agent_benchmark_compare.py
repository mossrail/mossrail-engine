"""Inert, reproducible comparison of declared external agent-benchmark receipts."""

from hashlib import sha256
from itertools import combinations
import json
import re
import unicodedata

from mossrail_document import fail

PLAN='mossrail.agent-benchmark-plan/v1'
RECEIPT='mossrail.agent-benchmark-receipt/v1'
REPORT='mossrail.agent-benchmark-comparison/v1'
ENGINES={'mossrail','godot','unity','unreal'}
BUDGET={'wall_ms','tokens','api_calls'}
IDENTITY={'scenario','scenario_sha256','requirements_sha256','agent','model','host_sha256','budget'}
KEY=re.compile(r'[a-z][a-z0-9_.-]{0,63}\Z')
PIN=re.compile(r'[0-9a-f]{64}\Z')
MAX_NUMBER=10**15


def need(ok,message,code='MR_AGENT_BENCHMARK'):
    if not ok:
        fail(code,message)


def label(value,limit=160):
    return (type(value) is str and 1<=len(value)<=limit and value==value.strip()
            and not any(unicodedata.category(c)[0]=='C' or unicodedata.category(c) in ('Zl','Zp') for c in value))


def pin(value):
    return type(value) is str and PIN.fullmatch(value) is not None


def integer(value,maximum=MAX_NUMBER):
    return type(value) is int and 0<=value<=maximum


def digest(value):
    return sha256(json.dumps(value,sort_keys=True,ensure_ascii=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def identity(data):
    need(type(data) is dict and data.keys()==IDENTITY,'Unexpected benchmark identity fields.')
    need(type(data['scenario']) is str and KEY.fullmatch(data['scenario']) and
         all(pin(data[k]) for k in ('scenario_sha256','requirements_sha256','host_sha256')) and
         label(data['agent']) and label(data['model']),'Invalid scenario, model, agent, hardware or requirement identity.')
    budget=data['budget']
    need(type(budget) is dict and budget.keys()==BUDGET and all(integer(v) for v in budget.values()) and
         budget['wall_ms']>0,'Invalid benchmark budget.')


def compare(plan,receipts):
    """Compare only like-for-like declared runs; no engines, files or instructions are opened."""
    fields={'schema','identity','engines','metrics'}
    need(type(plan) is dict and plan.keys()==fields and plan['schema']==PLAN,'Invalid benchmark plan envelope.')
    identity(plan['identity'])
    engines,metrics=plan['engines'],plan['metrics']
    need(type(engines) is list and 1<=len(engines)<=4 and all(type(v) is str and v in ENGINES for v in engines) and
         len(set(engines))==len(engines),'Use distinct declared engine labels.')
    need(type(metrics) is dict and 1<=len(metrics)<=32,'Invalid configured metric count.')
    for key,v in metrics.items():
        need(type(key) is str and KEY.fullmatch(key) is not None and type(v) is dict and
             v.keys()=={'unit','direction'} and label(v['unit'],32) and v['direction'] in ('lower','higher'),
             'Invalid metric direction or unit declaration.')
    need(type(receipts) is list and len(receipts)<=len(engines),'Too many external benchmark receipts.')

    rows={}
    required={'schema','identity','engine','engine_version','engine_sha256','evidence_sha256','status','metrics'}
    for r in receipts:
        need(type(r) is dict and required<=r.keys()<=required|{'usage'} and r['schema']==RECEIPT,
             'Invalid external receipt envelope or unsupported fields.')
        name,s=r['engine'],r['status']
        need(type(name) is str and name in engines and name not in rows and s in ('completed','failed','blocked'),
             'Unexpected or duplicate engine label or run status.')
        identity(r['identity'])
        need(digest(r['identity'])==digest(plan['identity']),
             'Receipt scenario, requirement, agent/model, host or budget identity differs from the plan.',
             'MR_AGENT_BENCHMARK_IDENTITY')
        need((s!='completed' and r['engine_version'] is None or label(r['engine_version'])) and
             all(pin(r[k]) or s!='completed' and r[k] is None for k in ('engine_sha256','evidence_sha256')),
             'Completed receipts must declare exact engine version and engine/evidence SHA-256.')
        vals,usage=r['metrics'],r.get('usage',{})
        need(type(vals) is dict and vals.keys()<=metrics.keys() and all(v is None or integer(v) for v in vals.values()),
             'Invalid external metric values.')
        need(type(usage) is dict and usage.keys()<=BUDGET and all(v is None or integer(v) for v in usage.values()),
             'Invalid actual budget usage.')
        # A plan may also surface a matching budget consumption field as a metric.
        if set(usage)&set(vals):
            need(all(vals[k] is None or usage[k] is None or vals[k]==usage[k] for k in set(usage)&set(vals)),
                 'Declared usage and metric values disagree.')
        actual={k:usage.get(k) for k in sorted(BUDGET)}
        over=[k for k,v in actual.items() if v is not None and v>plan['identity']['budget'][k]]
        complete_usage=all(v is not None for v in actual.values())
        rows[name]={'engine':name,'status':s,'engine_version':r['engine_version'],'engine_sha256':r['engine_sha256'],
                    'evidence_sha256':r['evidence_sha256'],'receipt_sha256':digest(r),
                    'metrics':{k:vals.get(k) for k in sorted(metrics)},'usage':actual,
                    'budget_status':'exceeded' if over else 'within' if complete_usage else 'unmeasured','over_budget':over}

    for name in engines:
        if name not in rows:
            rows[name]={'engine':name,'status':'missing','engine_version':None,'engine_sha256':None,
                        'evidence_sha256':None,'receipt_sha256':None,'usage':None,'budget_status':'unmeasured',
                        'over_budget':[],'metrics':{k:None for k in sorted(metrics)}}

    delta=[]
    for a,b in combinations(engines,2):
        left,right=rows[a],rows[b]
        compared={}
        for name,m in sorted(metrics.items()):
            x,y=left['metrics'][name],right['metrics'][name]
            if left['status'] != 'completed' or right['status'] != 'completed':
                value=None; why='missing_or_unsuccessful_run'
            elif left['budget_status']!='within' or right['budget_status']!='within':
                value=None; why='budget_not_attested_within_limit'
            elif x is None or y is None:
                value=None; why='unmeasured_metric'
            else:
                value=y-x; why=None
            compared[name]={'unit':m['unit'],'direction':m['direction'],'second_minus_first':value,'reason':why}
        delta.append({'first':a,'second':b,'metrics':compared})
    return {'schema':REPORT,'ok':True,'plan_sha256':digest(plan),'identity_sha256':digest(plan['identity']),
            'engines':[rows[name] for name in engines],'comparisons':delta,
            'scope':'Declared receipts and comparable units only. Missing is not zero; hashes are not authentication, and incomplete results do not establish relative superiority.'}
