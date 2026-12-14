"""Compile declarative ECS systems into deterministic, conflict-free waves."""
from copy import deepcopy
import re
from mossrail_document import Fault

ID=re.compile(r'[A-Za-z_][A-Za-z0-9_.-]{0,63}\Z')
LIFECYCLE={'destroy','spawn','resolve'}
FIELDS={'inspect':set(),'add':{'type','field','amount'},'set':{'type','data'},
        'remove':{'type'},'destroy':set(),'resolve':set(),'spawn':{'rows','count'}}

def need(ok,message,code='MR_ECS_SCHEDULE'):
    if not ok: raise Fault(code,message)

def ident(x):
    return type(x) is str and ID.fullmatch(x) is not None

def names(x):
    return type(x) is list and len(x)<=64 and all(map(ident,x)) and len(set(x))==len(x)

def number(x):
    return type(x) in (int,float) and -1e12<=x<=1e12

def schedule(systems):
    need(type(systems) is list and len(systems)<=64,'Expected at most 64 ECS systems.')
    entities={};footprints={};remaining={};budget=16384
    def check_data(val,depth=0):
        nonlocal budget
        budget-=1
        need(depth<=16 and budget>=0,'ECS data exceeds its structural budget.')
        typ=type(val)
        if val is None or typ is bool or number(val):
            return
        if typ is str:
            need(len(val)<=4096 and not any(0xd800<=ord(c)<=0xdfff for c in val),'Invalid ECS field text.')
            return
        if typ is list:
            need(len(val)<=256,'ECS component list too long.')
            for x in val:
                check_data(x,depth+1)
            return
        need(typ is dict and len(val)<=64 and all(map(ident,val)),'Invalid ECS data.')
        for x in val.values():
            check_data(x,depth+1)
    for system in systems:
        need(type(system) is dict and system.keys()=={'id','after','query','action'} and ident(system['id'])
             and system['id'] not in entities and names(system['after']),'Malformed or duplicate ECS system.')
        key=system['id'];query=system['query'];action=system['action']
        need(type(query) is dict and query.keys()=={'all','none','select'} and all(map(names,query.values()))
             and not set(query['all'])&set(query['none']) and len(query['select'])<=8,'Invalid ECS query.')
        kind=action.get('kind') if type(action) is dict else None
        need(type(kind) is str and kind in FIELDS and action.keys()=={'kind',*FIELDS[kind]},'Unknown or malformed ECS action.')
        if 'type' in action:
            need(ident(action['type']),'Expected an ECS component type ID.')
        if kind=='add':
            amount=action['amount']
            need(ident(action['field']) and (number(amount) or type(amount) is dict and
                 amount.keys()=={'resource'} and ident(amount['resource'])),'Invalid ECS numeric action.')
        if kind=='set':
            need(type(action['data']) is dict,'ECS set needs component data.')
            check_data(action['data'])
        if kind=='spawn':
            n=action['count'];rows=action['rows']
            need(type(n) is int and 1<=n<=64 and type(rows) is dict and 1<=len(rows)<=16
                 and all(ident(k) and type(v) is dict for k,v in rows.items()),'Invalid ECS spawn batch.')
            check_data(rows)
        remaining[key]=set(system['after']);entities[key]=deepcopy(system)
        read=set(query['all'])|set(query['none'])|set(query['select'])
        write={action['type']} if kind in ('add','set','remove') else set()
        footprints[key]=(read,write,kind in LIFECYCLE)
    need(all(deps<=entities.keys() for deps in remaining.values()),'ECS dependency names an unknown system.')
    waves=[]
    while remaining:
        ready=sorted(k for k,deps in remaining.items() if not deps)
        need(bool(ready),'ECS system dependency cycle.','MR_ECS_SCHEDULE_CYCLE')
        selected=[];reads=set();writes=set()
        for key in ready:
            read,write,barrier=footprints[key]
            if barrier:
                if not selected:
                    selected.append(key)
                break
            if write&(reads|writes) or read&writes:
                continue
            selected.append(key);reads.update(read);writes.update(write)
        waves.append([entities[k] for k in selected])
        for key in selected:
            del remaining[key]
        for deps in remaining.values():
            deps.difference_update(selected)
    return waves
