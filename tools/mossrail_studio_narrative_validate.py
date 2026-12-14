"""Authored narrative bible integrity and bounded exact reachability."""
from collections import defaultdict, deque
import re

ID=re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z')
LANG={'pt-BR','en'}
OPPOSITES=({'ally','enemy'},{'allied','hostile'},{'trust','distrust'},{'alive','dead'},{'supports','opposes'})


def _need(ok,msg):
    if not ok:
        raise ValueError(msg)


def _id(v):
    return type(v) is str and len(v)<=64 and ID.fullmatch(v) is not None


def _text(v):
    return type(v) is str and 1<=len(v)<=1024 and bool(v.strip()) and all(
        (ord(c)>=32 or c=='\n') and not 0xD800<=ord(c)<=0xDFFF for c in v)


def _dict(v,keys):
    return type(v) is dict and v.keys()==set(keys.split())


def _ids(values,cap=64):
    return (type(values) is list and len(values)<=cap and all(map(_id,values))
            and len(set(values))==len(values))


def _index(rows,keys,cap):
    _need(type(rows) is list and len(rows)<=cap,'Invalid bounded bible table.')
    result={}
    for row in rows:
        _need(_dict(row,keys) and _id(row['id']) and row['id'] not in result,'Invalid or duplicate bible record.')
        result[row['id']]=row
    return result


def _localized(text):
    return type(text) is dict and text.keys()==LANG and all(map(_text,text.values()))


def validate(bible):
    required='factions characters relations rules timeline start initial_flags initial_knowledge nodes arcs'
    _need(type(bible) is dict and set(required.split()) <= bible.keys() <= set(required.split())|{'flag_invariants'},'Expected the narrative bible fields.')
    factions=_index(bible['factions'],'id goal',64)
    chars=_index(bible['characters'],'id faction motivation',128)
    rules=_index(bible['rules'],'id text',128)
    timeline=_index(bible['timeline'],'id tick after text',256)
    _need(all(_text(r['goal']) for r in factions.values()) and
          all(_id(r['faction']) and r['faction'] in factions and _text(r['motivation']) for r in chars.values())
          and all(_text(r['text']) for r in rules.values()),'Invalid faction, motivation, or narrative rule.')
    diagnostics=[]
    def note(code,**evidence):
        diagnostics.append({'code':code,**evidence})
    relations=bible['relations']
    _need(type(relations) is list and len(relations)<=512,'Relationship budget exceeded.')
    pairs=defaultdict(set); turns=set()
    for row in relations:
        _need(_dict(row,'from to kind') and all(_id(row[k]) for k in ('from','to','kind'))
              and row['from'] in chars and row['to'] in chars and row['from']!=row['to'],
              'Invalid relationship reference.')
        a,b,k=(row[s] for s in ('from','to','kind'))
        _need((a,b,k) not in turns,'Duplicate relationship.')
        turns.add((a,b,k))
        pair=tuple(sorted((a,b))) if k in {'ally','enemy','allied','hostile'} else (a,b)
        pairs[pair].add(k)
    for (a,b),kinds in sorted(pairs.items()):
        for opposite in OPPOSITES:
            if opposite<=kinds:
                note('relationship-contradiction',source=a,target=b,kinds=sorted(opposite))
    for row in timeline.values():
        _need(type(row['tick']) is int and 0<=row['tick']<=2**31-1 and _ids(row['after'])
              and all(x in timeline for x in row['after']) and _text(row['text']),
              'Invalid timeline timestamp or prerequisite.')
    for key,row in sorted(timeline.items()):
        for parent in sorted(row['after']):
            if timeline[parent]['tick']>=row['tick']:
                note('timeline-order',event=key,prerequisite=parent)
    nodes,flags,initial,arcs,start=(bible[k] for k in ('nodes','initial_flags','initial_knowledge','arcs','start'))
    _need(type(flags) is dict and len(flags)<=32 and all(_id(k) and type(v) is bool for k,v in flags.items())
          and _ids(initial) and type(nodes) is dict and 1<=len(nodes)<=128 and all(map(_id,nodes))
          and _id(start) and start in nodes and type(arcs) is dict and len(arcs)<=64 and all(map(_id,arcs)),
          'Invalid start, flag table or authored nodes/arcs.')
    invariants=bible.get('flag_invariants',[])
    _need(type(invariants) is list and len(invariants)<=64 and all(
        _dict(row,'id forbid') and _id(row['id']) and type(row['forbid']) is dict
        and bool(row['forbid']) and row['forbid'].keys()<=flags.keys()
        and all(type(v) is bool for v in row['forbid'].values()) for row in invariants),
        'Invalid named flag invariant.')
    _need(len({row['id'] for row in invariants})==len(invariants),'Duplicate flag invariant.')
    def flag_witness(key,enabled):
        for r in invariants:
            if all((f in enabled)==v for f,v in r['forbid'].items()):
                note('flag-contradiction',node=key,invariant=r['id'],flags=sorted(enabled))
    known=set(initial); choices={}
    for key,row in sorted(nodes.items()):
        _need(_dict(row,'after speaker lines needs choices') and _id(row['after']) and row['after'] in timeline
              and _id(row['speaker']) and row['speaker'] in chars and _localized(row['lines']) and
              _ids(row['needs']) and type(row['choices']) is list and len(row['choices'])<=16,
              'Invalid narrative node, text or time anchor.')
        seen=set()
        for choice in row['choices']:
            _need(_dict(choice,'id labels to guard set learn') and _id(choice['id']) and choice['id'] not in seen
                  and _localized(choice['labels']) and _id(choice['to']) and choice['to'] in nodes
                  and _ids(choice['learn']) and all(type(choice[k]) is dict and choice[k].keys()<=flags.keys()
                  and all(type(v) is bool for v in choice[k].values()) for k in ('guard','set')),
                  'Invalid choice references, locale, guards, or flag updates.')
            seen.add(choice['id']); known.update(choice['learn'])
            choices[key,choice['id']]=choice
    _need(len(known)<=256,'Authored knowledge exceeds its budget.')
    for key,row in sorted(nodes.items()):
        for missing in sorted(set(row['needs'])-known):
            note('knowledge-undeclared',node=key,knowledge=missing)
    for arc,path in sorted(arcs.items()):
        _need(_ids(path,128) and bool(path) and all(key in nodes for key in path),'Invalid narrative arc path.')
    for (key,cid),choice in sorted(choices.items()):
        other=nodes[choice['to']]['after']
        if timeline[other]['tick']<timeline[nodes[key]['after']]['tick']:
            note('choice-time-reversal',node=key,choice=cid,target=choice['to'])
    seed=(start,frozenset(k for k,v in flags.items() if v),frozenset(initial))
    queue=deque(); states=set(); found=set(); links=set(); checks=0
    if set(nodes[start]['needs'])<=seed[2]:
        queue.append(seed); states.add(seed)
    else:
        note('start-knowledge-missing',node=start)
    while queue:
        key,enabled,knowledge=queue.popleft()
        flag_witness(key,enabled)
        for row in nodes[key]['choices']:
            checks+=1
            _need(checks<=65536,'Narrative state-transition budget exceeded; reachability unknown.')
            other=row['to']
            if timeline[nodes[other]['after']]['tick']<timeline[nodes[key]['after']]['tick']:
                continue
            if any((f in enabled)!=v for f,v in row['guard'].items()):
                continue
            next_flags=(enabled-set(row['set']))|{k for k,v in row['set'].items() if v}
            next_knowledge=knowledge|set(row['learn'])
            if not set(nodes[other]['needs'])<=next_knowledge:
                continue
            found.add((key,row['id'])); links.add((key,other))
            item=(other,next_flags,next_knowledge)
            if item not in states:
                _need(len(states)<4096,'Narrative reachable-state budget exceeded; reachability unknown.')
                states.add(item); queue.append(item)
    reached={row[0] for row in states}
    for key in sorted(nodes.keys()-reached):
        note('unreachable-node',node=key)
    for key,cid in sorted(choices.keys()-found):
        note('unreachable-choice',node=key,choice=cid)
    for arc,path in sorted(arcs.items()):
        if any(key not in reached for key in path) or any(k not in links for k in zip(path,path[1:])):
            note('unverified-arc',arc=arc)
    return {'schema':'mossrail.studio-narrative-validate/v1','passed':not diagnostics,
            'diagnostics':diagnostics,'reachable_nodes':sorted(reached),
            'reachable_choices':[{'node':node,'choice':choice} for node,choice in sorted(found)],
            'explored_states':len(states),'transition_checks':checks,
            'arc_scope':'reachable-nodes-and-observed-edges-not-one-joint-run'}
