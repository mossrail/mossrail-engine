"""Declarative fictional arena schedules and observation-bound defenses."""
from copy import deepcopy

from mossrail_arena import validate, name
from mossrail_document import fail

SCHEMA='mossrail.studio-encounter-plan/v1'


def _need(ok,message):
    if not ok:
        fail('MR_STUDIO_ENCOUNTER_PLAN',message)


def _int(x,low,high):
    return type(x) is int and low<=x<=high


def build(base,profile,*,observed=None):
    """Generate arena commands; scout cast observations are optional and never inferred."""
    actors,abilities,_=validate(base)
    _need(type(profile) is dict and profile.keys()=={'boss','hero','phases','support','defense'},
          'Expected an explicit encounter timeline and defense policy.')
    boss,hero,phases,support,defense=(profile[k] for k in ('boss','hero','phases','support','defense'))
    _need(name(boss) and name(hero) and boss in actors and hero in actors and
          actors[boss]['team']!=actors[hero]['team'] and type(phases) is list and 1<=len(phases)<=16
          and type(support) is list and len(support)<=64,'Invalid opposing actors or encounter schedule budget.')
    _need(defense is None or (type(defense) is dict and defense.keys()=={'mode','delay'}
          and defense['mode'] in ('block','parry','dodge') and _int(defense['delay'],1,60)),
          'A defense must have a visible-cast reaction delay.')
    out=deepcopy(base); commands=out['commands']; schedule=[]; planned={}; names=set(); prev=0

    def spell(actor,target,key,tick,end):
        power=abilities[key]
        release=tick+power['windup']
        _need(release<end and len(commands)<=510,'A cast cannot finish before its exclusive window or command cap.')
        commands.extend(({'tick':tick,'actor':actor,'kind':'cast','value':key,'target':target},
                         {'tick':release,'actor':actor,'kind':'release'}))
        return release

    for phase in phases:
        _need(type(phase) is dict and phase.keys()=={'id','start','end','period','patterns'},
              'Unexpected encounter phase fields.')
        key,a,b,period,patterns=(phase[k] for k in ('id','start','end','period','patterns'))
        _need(name(key) and key not in names and _int(a,prev,base['ticks']-1) and _int(b,a+1,base['ticks'])
              and _int(period,1,b-a) and type(patterns) is list and 1<=len(patterns)<=16,
              'Invalid or overlapping encounter phase window.')
        names.add(key); prev=b; offsets=set(); recipe=[]
        for row in patterns:
            _need(type(row) is dict and row.keys()=={'at','ability'} and _int(row['at'],0,period-1)
                  and row['at'] not in offsets and name(row['ability']) and row['ability'] in abilities,
                  'Invalid boss pattern slot or ability.')
            offset,aid=row['at'],row['ability']
            power=abilities[aid]
            _need(power['style']!='heal' and power['windup']>=1 and offset+power['windup']<period,
                  'Boss casts must have visible lead and finish inside one cycle.')
            offsets.add(offset); recipe.append((offset,aid))
        phase_count=0; busy_until=-1
        for start in range(a,b,period):
            for offset,aid in sorted(recipe):
                t=start+offset
                if t+abilities[aid]['windup']>=b:
                    continue
                _need(t>busy_until,'Authored boss windup windows overlap.')
                release=spell(boss,hero,aid,t,b)
                busy_until=release
                planned[t,aid]=release
                phase_count+=1
        _need(phase_count>0,'Phase does not contain any complete cast.')
        schedule.append({'id':key,'start':a,'end':b,'period':period,'casts':phase_count})
    support_rows=[]
    for row in support:
        _need(type(row) is dict and row.keys()=={'actor','target','tick','ability'},'Invalid support schedule fields.')
        actor,target,tick,aid=(row[k] for k in ('actor','target','tick','ability'))
        _need(name(actor) and name(target) and actor in actors and target in actors and actor!=target
              and actors[actor]['team']==actors[target]['team'] and _int(tick,0,base['ticks']-1)
              and name(aid) and aid in abilities and abilities[aid]['style']=='heal',
              'Support must heal a declared ally.')
        support_rows.append({**row,'release':spell(actor,target,aid,tick,base['ticks'])})
    guards=[]
    if observed is not None:
        _need(type(observed) is list and len(observed)<=4096,'Invalid scout observation budget.')
        previous=-1; seen=set(); guard_ticks=set()
        for i,event in enumerate(observed):
            _need(type(event) is dict and type(event.get('type')) is str and
                  _int(event.get('tick'),max(0,previous),base['ticks']-1),'Invalid chronological scout observation.')
            previous=event['tick']
            if defense is None or event['type']!='cast' or event.get('source')!=boss or event.get('target')!=hero:
                continue
            aid=event.get('ability')
            if not name(aid) or (previous,aid) not in planned:
                continue
            _need((previous,aid) not in seen,'Duplicate scout cast evidence.')
            seen.add((previous,aid))
            react=previous+defense['delay']
            if react>planned[previous,aid] or react in guard_ticks:
                continue
            _need(len(commands)<512,'Arena command cap exceeded while scheduling defense.')
            guard_ticks.add(react)
            commands.append({'tick':react,'actor':hero,'kind':'guard','value':defense['mode']})
            guards.append({'event':i,'cast_tick':previous,'guard_tick':react,'ability':aid,'mode':defense['mode']})
    order={'lock':0,'guard':1,'cast':2,'release':3}
    commands.sort(key=lambda row:(row['tick'],order[row['kind']],row['actor']))
    validate(out)
    return {'scenario':out,'receipt':{'schema':SCHEMA,'boss':boss,'hero':hero,'phases':schedule,
            'support':support_rows,'guards':guards,
            'reaction_source':'observed-scout-casts' if observed is not None else 'none-unobserved',
            'scope':'authored-fantasy-encounter-schedule'}}
