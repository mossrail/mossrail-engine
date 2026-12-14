"""Headless deterministic game-fantasy combat, not a real-world weapon model."""
from hashlib import sha256
from math import isqrt
import re

from mossrail_arena_actions import queue,release
from mossrail_arena_geometry import advance,dist2,hit_order,near
from mossrail_arena_feedback import settle
from mossrail_arena_rules import damage,guard,pay
from mossrail_document import decode,encode,fail

ID=re.compile(r'[A-Za-z][A-Za-z0-9_.-]{0,47}\Z')
ACTOR={'id','team','pos','radius','life','shield','energy','mana','stamina','armor','resist'}
POWER={'id','style','kind','damage','range','radius','speed','resource','cost','cooldown',
       'windup','max_charge','combo_window','critical_ppm','critical_multiplier_ppm','stagger',
       'invulnerability','knockback'}
KINDS={'physical','arcane','frost'}
STYLES={'melee','orb','beam','area','heal'}
RESOURCES={'mana','energy','stamina','none'}

def name(v):
    return type(v) is str and ID.fullmatch(v) is not None

def integer(v,lo,hi):
    return type(v) is int and lo<=v<=hi

def need(ok,message,code='MR_ARENA_SCENARIO'):
    if not ok:
        fail(code,message)

def validate(doc):
    need(type(doc) is dict and doc.keys()=={'schema','ticks','seed','friendly_fire','actors','abilities','commands'}
         and doc['schema']=='mossrail.arena/v1' and integer(doc['ticks'],1,600)
         and integer(doc['seed'],0,2**32-1) and type(doc['friendly_fire']) is bool,'Expected exact v1 arena.')
    need(type(doc['actors']) is list and 2<=len(doc['actors'])<=16 and type(doc['abilities']) is list
         and 1<=len(doc['abilities'])<=32 and type(doc['commands']) is list and len(doc['commands'])<=512,
         'Arena exceeds actor, ability or command bounds.')
    actors={};abilities={}
    for row in doc['actors']:
        need(type(row) is dict and row.keys()==ACTOR and name(row['id']) and row['id'] not in actors
             and name(row['team']) and type(row['pos']) is list and len(row['pos'])==3 and
             all(integer(n,-100_000,100_000) for n in row['pos']) and integer(row['radius'],1,200)
             and integer(row['life'],1,100_000) and all(integer(row[k],0,100_000) for k in
             ('shield','energy','mana','stamina','armor')) and type(row['resist']) is dict
             and row['resist'].keys()<=KINDS and all(integer(v,0,1_000_000) for v in row['resist'].values()),
             'Invalid actor or resistance table.')
        actors[row['id']]={**row,'max_life':row['life'],'guard':None,'stagger_until':0,'invulnerable_until':0,
                           'queued':None,'cooldowns':{},'combo':{'count':0,'until':0},'lock':None}
    for row in doc['abilities']:
        need(type(row) is dict and row.keys()==POWER and name(row['id']) and row['id'] not in abilities
             and type(row['kind']) is str and row['kind'] in KINDS and type(row['style']) is str
             and row['style'] in STYLES and type(row['resource']) is str and row['resource'] in RESOURCES
             and integer(row['damage'],1,10_000) and all(integer(row[k],0,20_000) for k in ('range','radius','speed'))
             and (row['style']!='orb' or row['speed']>0 and row['range']>0)
             and integer(row['cost'],0,100_000) and (row['resource']!='none' or row['cost']==0) and
             all(integer(row[k],0,60) for k in ('cooldown','windup','max_charge','combo_window','stagger','invulnerability'))
             and integer(row['critical_ppm'],0,1_000_000) and integer(row['critical_multiplier_ppm'],1_000_000,4_000_000)
             and integer(row['knockback'],0,500),'Invalid bounded fictional ability.')
        abilities[row['id']]=dict(row)
    by_tick={}
    last=-1
    for c in doc['commands']:
        need(type(c) is dict and {'tick','actor','kind'}<=c.keys()
             and integer(c['tick'],max(0,last),doc['ticks']-1) and name(c['actor']) and c['actor'] in actors
             and type(c['kind']) is str,'Invalid or unordered arena command.')
        last=c['tick']
        fields={'tick','actor','kind'}
        kind=c['kind']
        if kind=='cast':
            need(fields|{'value'}<=c.keys()<=fields|{'value','target'} and name(c['value'])
                 and c['value'] in abilities and ('target' not in c or name(c['target']) and c['target'] in actors),
                 'Cast refers to an unknown ability or target.')
        elif kind=='guard':
            need(c.keys()==fields|{'value'} and c['value'] in ('dodge','parry','block'),'Unknown guard action.')
        elif kind=='lock':
            need(c.keys()==fields|{'target'} and name(c['target']) and c['target'] in actors,'Unknown lock target.')
        elif kind=='release':
            need(c.keys()==fields,'Release takes no extra fields.')
        else:
            fail('MR_ARENA_SCENARIO','Unknown arena command.')
        group=by_tick.setdefault(last,[])
        need(len(group)<16 and not any(x['actor']==c['actor'] and x['kind']==kind for x in group),
             'Too many or repeated same-kind commands for this tick.')
        group.append(dict(c))
    return dict(sorted(actors.items())),abilities,by_tick

def shifted(pos,away,amount):
    direction=tuple(a-b for a,b in zip(pos,away))
    length=isqrt(dist2(pos,away))
    if not length or not amount:
        return list(pos)
    return [max(-1_000_000,min(1_000_000,p+(abs(d)*amount//length)*(-1 if d<0 else 1)))
            for p,d in zip(pos,direction)]

def run(workspace,scenario):
    raw,_=workspace.read(scenario,256*1024)
    doc=decode(raw)
    actors,abilities,commands=validate(doc)
    events=[];orbs=[];roll_index=0
    timeline=[]
    def emit(kind,tick,who,**extra):
        need(len(events)<4096,'Arena event limit exceeded.','MR_ARENA_BUDGET')
        events.append({'type':kind,'tick':tick,'source':who,**extra})
    def hostile(source):
        src=actors[source]
        return [a for i,a in actors.items() if i!=source and a['life']>0 and
                (doc['friendly_fire'] or a['team']!=src['team'])]
    def target(source,aid,preferred):
        owner=actors[source]
        friendly=aid['style']=='heal'
        pool=([a for a in actors.values() if a['life']>0 and a['team']==owner['team']] if friendly else hostile(source))
        by_id={a['id']:a for a in pool}
        if preferred is not None:
            return by_id.get(preferred)
        locked=by_id.get(owner['lock'])
        if locked is not None:
            return locked
        return min(pool,key=lambda a:(dist2(owner['pos'],a['pos']),a['id']),default=None)
    def impact(who,id_,ability,tick,origin):
        nonlocal roll_index
        a=actors[id_]
        if not a['life']:
            return
        marker=sha256(f"{doc['seed']}:{roll_index}:{who}:{id_}".encode('ascii')).digest()
        roll=int.from_bytes(marker[:8],'big')%1_000_000
        roll_index+=1
        result=damage(a,ability,tick,roll)
        if result['life_damage'] and ability['knockback']:
            a['pos']=shifted(a['pos'],origin,ability['knockback'])
        emit('impact',tick,who,target=id_,ability=ability['id'],**result)
        if result['defeated']:
            emit('defeat',tick,who,target=id_,ability=ability['id'])
    def dispatch(who,pending,tick):
        if pending is None:
            return
        owner=actors[who]
        a=dict(abilities[pending['id']])
        style=a['style']
        aim=target(who,a,pending['target'])
        start=list(owner['pos'])
        a['damage'] += a['damage']*(pending['charge']+min(4,pending['combo']-1))//8
        if aim is None and (style!='area' or pending['target'] is not None) or aim is not None and (
                dist2(start,aim['pos'])>(a['range']+aim['radius'])**2):
            emit('miss',tick,who,target=pending['target'],ability=a['id'],reason='range-or-team')
            return
        emit('release',tick,who,target=aim['id'] if aim is not None else None,ability=a['id'],
             charge=pending['charge'],combo=pending['combo'])
        if style=='heal':
            old=aim['life']
            aim['life']=min(aim['max_life'],old+a['damage'])
            emit('heal',tick,who,target=aim['id'],healed=aim['life']-old,ability=a['id'])
        elif style=='melee':
            impact(who,aim['id'],a,tick,start)
        elif style=='area':
            point=aim['pos'][:] if aim else start
            for ident in near(point,hostile(who),a['radius']):
                impact(who,ident,a,tick,point)
        elif style=='beam':
            hit=hit_order(start,aim['pos'],hostile(who),a['radius'])
            if hit:
                impact(who,hit[0],a,tick,start)
            owner['pos']=shifted(start,aim['pos'],a['knockback']//4)
        else:
            need(len(orbs)<128,'Too many concurrent fictional effects.','MR_ARENA_BUDGET')
            orbs.append({'source':who,'pos':start,'end':list(aim['pos']),'ability':a})
            owner['pos']=shifted(start,aim['pos'],a['knockback']//4)
            emit('launched',tick,who,target=aim['id'],ability=a['id'])

    for tick in range(doc['ticks']):
        previous=len(events)
        for c in commands.get(tick,()):
            who=c['actor'];owner=actors[who];kind=c['kind']
            if owner['life']<=0:
                emit('denied',tick,who,reason='defeated')
                continue
            if kind=='guard':
                if guard(owner,c['value'],tick):
                    emit('guard',tick,who,status=c['value'])
                else:
                    emit('denied',tick,who,reason='guard')
            elif kind=='lock':
                owner['lock']=c['target']
                emit('lock',tick,who,target=c['target'])
            elif kind=='release':
                dispatch(who,release(owner,tick),tick)
            else:
                a=abilities[c['value']]
                if queue(owner,a,c.get('target'),tick,lambda a,b:pay(a,b['resource'],b['cost'])):
                    emit('cast',tick,who,target=c.get('target'),ability=a['id'])
                else:
                    emit('denied',tick,who,ability=a['id'],reason='cost-or-window')
        for who,owner in actors.items():
            dispatch(who,release(owner,tick,forced=True),tick)
        remaining=[]
        for orb in orbs:
            a=orb['ability'];pos=orb['pos'];who=orb['source']
            next_pos=advance(pos,orb['end'],a['speed'])
            hit=hit_order(pos,next_pos,hostile(who),a['radius'])
            if hit:
                impact(who,hit[0],a,tick,pos)
            elif tuple(orb['end'])!=next_pos:
                remaining.append({**orb,'pos':list(next_pos)})
            else:
                emit('miss',tick,who,ability=a['id'],reason='orb-expired')
        orbs=remaining
        # Hash gameplay state independent of visual presentation hold times.
        state_hash=sha256(encode({'actors':actors,'orbs':orbs,'roll_index':roll_index})).hexdigest()
        timeline.append({'tick':tick,'state_sha256':state_hash,'events':len(events)-previous,'orb_count':len(orbs)})
    f=settle(events)
    holds={row['tick']:row['hitstop_ticks'] for row in f['frames']}
    display_tick=0
    for frame in timeline:
        frame['display_tick']=display_tick
        frame['hold_ticks']=holds.get(frame['tick'],0)
        display_tick+=1+frame['hold_ticks']
    return {'schema':'mossrail.arena-report/v1','source_sha256':sha256(raw).hexdigest(),'actors':actors,
            'events':events,'timeline':timeline,'feedback':f,'visual_duration_ticks':display_tick}

def feedback_track(report):
    """Convert actually emitted feedback cues to the audio stage's event format."""
    limit=report['visual_duration_ticks']
    need(1<=limit<=3600,'Arena feedback presentation exceeds 3600 frames.','MR_ARENA_BUDGET')
    schedule=[{'frame':i,'events':[]} for i in range(limit)]
    offsets={row['tick']:row['display_tick'] for row in report['timeline']}
    for cue in report['feedback']['cues']:
        at=offsets[cue['tick']]
        for channel in ('sound','animation','particle'):
            schedule[at]['events'].append({'type':cue[channel],'channel':channel,'source':cue['source'],
                                          'target':cue['target']})
    return {'version':1,'fps':60,'frame_count':limit,'frames':schedule}
