"""Report semantic archetypes and changes from native worlds, not storage layout."""
from collections import defaultdict
from mossrail_document import Fault

def handle(slot,generation):
    return {'slot':slot,'generation':generation}

def index(world):
    def need(ok):
        if not ok: raise Fault('MR_ECS_ARCHETYPE','Invalid native snapshot for inspection.')
    need(type(world) is dict and world.get('version')==1)
    slots,types=world.get('slots'),world.get('types')
    need(type(slots) is list and len(slots)<=100000 and type(types) is dict and len(types)<=256)
    live={};schemas={};count=0
    for i,r in enumerate(slots):
        need(type(r) is list and len(r)==2 and type(r[0]) is int and type(r[1]) is bool)
        if r[1]:
            live[i]=(r[0],{})
    for name,t in sorted(types.items()):
        need(type(t) is dict and type(t.get('fields')) is dict and type(t.get('rows')) is list)
        schemas[name]=t['fields'];count+=len(t['rows'])
        need(count<=400000)
        for slot,data in t['rows']:
            need(type(slot) is int and slot in live and type(data) is dict and name not in live[slot][1])
            live[slot][1][name]=data
    return live,schemas

def inspect(world):
    live,schemas=index(world)
    groups=defaultdict(list);edges=[]
    for slot,(generation,components) in live.items():
        h=handle(slot,generation)
        groups[tuple(sorted(components))].append(h)
        p=components.get('Parent')
        if p is not None and type(p.get('slot')) is int and type(p.get('generation')) is int:
            target=p['slot'];gen=p['generation']
            edges.append({'component':'Parent','child':h,'parent':handle(target,gen),
                          'resolved':target in live and live[target][0]==gen})
    return {'archetypes':[{'signature':list(k),'entities':groups[k],'count':len(groups[k])} for k in sorted(groups)],
            'tag_templates':[{'component':n,'shared_value':{}} for n,s in schemas.items() if not s],
            'dependencies':edges,'live_count':len(live),'scope':'authoring-index-not-native-storage'}

def observers(base,world):
    old,os=index(base);new,ns=index(world);events=[]
    for n in sorted(os.keys()|ns.keys()):
        if os.get(n)!=ns.get(n):
            events.append({'kind':'schema_changed','component':n,'before':os.get(n),'after':ns.get(n)})
    for slot in sorted(old.keys()|new.keys()):
        a,left=old.get(slot,(None,{}));b,right=new.get(slot,(None,{}))
        if a!=b:
            if a is not None:
                events.append({'kind':'destroy','entity':handle(slot,a),'components':sorted(left)})
            if b is not None:
                events.append({'kind':'spawn','entity':handle(slot,b),'components':sorted(right)})
        else:
            h=handle(slot,b)
            for n in sorted(left.keys()|right.keys()):
                if n not in left or n not in right:
                    events.append({'kind':'component_added' if n not in left else 'component_removed',
                                   'entity':h,'component':n})
                    continue
                changes=[x for x in sorted(left[n].keys()|right[n].keys()) if left[n].get(x)!=right[n].get(x)]
                if changes:
                    events.append({'kind':'fields_changed','entity':h,'component':n,'fields':changes})
    return events
