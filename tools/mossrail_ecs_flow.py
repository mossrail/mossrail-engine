"""Execute a revisioned native ECS workflow with deterministic parallel reads."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import tempfile
from time import monotonic

from mossrail_document import decode, encode, fail
from mossrail_ecs_schedule import schedule, ident, number

SCHEMA='mossrail.ecs-flow/v1'

def need(ok,message,code='MR_ECS_FLOW'):
    if not ok:
        fail(code,message)

def digest(doc):
    return hashlib.sha256(json.dumps(doc,ensure_ascii=False,sort_keys=True,allow_nan=False,
                                    separators=(',',':')).encode()).hexdigest()

def validate(doc):
    need(type(doc) is dict and doc.keys()=={'schema','initial','systems','resources','ticks','select'} and
         doc['schema']==SCHEMA and type(doc['initial']) is list and 1<=len(doc['initial'])<=512
         and type(doc['ticks']) is int and 1<=doc['ticks']<=16 and type(doc['resources']) is dict and
         len(doc['resources'])<=64 and all(ident(k) and number(v) for k,v in doc['resources'].items()) and
         type(doc['select']) is list and len(doc['select'])<=64 and all(map(ident,doc['select']))
         and len(set(doc['select']))==len(doc['select']),'Invalid bounded ECS plan.')
    waves=schedule(doc['systems'])
    need(sum(map(len,waves))*doc['ticks']<=128,'ECS plan exceeds system execution budget.','MR_ECS_FLOW_BUDGET')
    for wave in waves:
        for system in wave:
            a=system['action'];q=system['query']
            if a['kind']=='add':
                need(a['type'] not in q['none'],'Numeric action cannot exclude its destination component.')
                if type(a['amount']) is dict:
                    need(a['amount']['resource'] in doc['resources'],'Unknown workflow resource.')
    return waves

def commands(job,snapshot,engine,scratch,resources):
    from mossrail_ecs_native import invoke
    action=job['action'];kind=action['kind'];query={k:list(v) for k,v in job['query'].items()}
    if kind=='resolve':
        return [],[{'op':'resolve_transforms_2d'}]
    if kind=='spawn':
        out=[]
        for i in range(action['count']):
            bind='flowSpawn'+str(i)
            out.append({'op':'spawn','as':bind})
            out.extend({'op':'set','entity':bind,'type':c,'data':value} for c,value in sorted(action['rows'].items()))
        return [],out
    if kind=='add':
        for k in ('all','select'):
            if action['type'] not in query[k]:
                query[k].append(action['type'])
    need(len(query['select'])<=8,'Native projection exceeds eight component types.')
    q=invoke(engine,snapshot,[{'op':'query',**query,'limit':250}],scratch)['results'][0]
    need(q['total']==len(q['rows']),'Workflow query must fit 250 rows, refusing a partial write.','MR_ECS_FLOW_BUDGET')
    result=q['rows']
    if kind=='inspect':
        return result,[]
    patch=[]
    for row in result:
        handle=row['entity'];typ=action.get('type')
        if kind=='destroy':
            patch.append({'op':'destroy','entity':handle})
        elif kind=='remove':
            patch.append({'op':'remove','entity':handle,'type':typ})
        else:
            if kind=='set':
                value=action['data']
            else:
                value=dict(row['components'][typ])
                field=action['field']
                increment=action['amount']
                if type(increment) is dict:
                    increment=resources[increment['resource']]
                need(field in value and number(value[field]) and number(value[field]+increment),
                     'Arithmetic field or result is not a bounded finite number.')
                value[field]+=increment
            patch.append({'op':'set','entity':handle,'type':typ,'data':value})
    return result,patch

def run(workspace,engine,plan):
    from mossrail_ecs_archetypes import inspect,observers
    from mossrail_ecs_delta import apply,delta,select
    from mossrail_ecs_native import invoke
    data=decode(workspace.read(plan,256*1024)[0])
    waves=validate(data)
    exe=Path(engine).absolute()
    started=monotonic()
    with tempfile.TemporaryDirectory(prefix='mossrail-ecs-flow-') as path:
        scratch=Path(path)
        base=invoke(exe,None,data['initial'],scratch)['world']
        world=base
        steps=[];work=0;events=[]
        with ThreadPoolExecutor(max_workers=4) as pool:
            for tick in range(data['ticks']):
                queries={};trace=[]
                for wave in waves:
                    need(monotonic()-started<65,'ECS workflow reached deadline.','MR_ECS_FLOW_BUDGET')
                    snapshot=world
                    futures=[pool.submit(commands,s,snapshot,exe,scratch,data['resources']) for s in wave]
                    merged=[]
                    for sys,future in zip(wave,futures):
                        observed,ops=future.result()
                        queries[sys['id']]={'count':len(observed),'digest':digest(observed)}
                        if sys['action']['kind']=='inspect':
                            queries[sys['id']]['rows']=observed
                        merged.extend(ops)
                    work+=len(merged)
                    need(len(merged)<=2048 and work<=8192,'ECS command budget exceeded.','MR_ECS_FLOW_BUDGET')
                    if merged:
                        world=invoke(exe,snapshot,merged,scratch)['world']
                        events.extend({'tick':tick,'wave':len(trace),**event} for event in observers(snapshot,world))
                        need(len(events)<=32768,'Observer event budget exceeded.','MR_ECS_FLOW_BUDGET')
                    trace.append([s['id'] for s in wave])
                steps.append({'tick':tick,'waves':trace,'queries':queries,'world_sha256':digest(world)})
        receipt=delta(base,world)
        restored=apply(base,receipt)
        verify=invoke(exe,restored,[{'op':'query','limit':0}],scratch)['world']
        need(digest(verify)==digest(world),'Replicated ECS snapshot differs from native world.','MR_ECS_FLOW_REPLAY')
        projected=select(world,data['select'])
        need(digest(invoke(exe,projected,[{'op':'query','limit':0}],scratch)['world'])==digest(projected),
             'Selective snapshot failed native reimport.','MR_ECS_FLOW_REPLAY')
    report={'schema':'mossrail.ecs-flow-report/v1','world':world,'projected':projected,
            'archetypes':inspect(world),'events':events,'steps':steps,'resources':data['resources'],
            'replication':{'delta':receipt,'verified':True,'before_sha256':digest(base),'after_sha256':digest(world)}}
    need(len(encode(report))<=16*1024**2,'Workflow report exceeds 16 MiB.','MR_ECS_FLOW_BUDGET')
    return report
