"""Ordered onboarding gates from observed runtime events; detached checksummed saves."""
import hashlib
import json
import re

ID=re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z')
STATE='mossrail.studio-onboarding-state/v1'
SNAPSHOT='mossrail.studio-onboarding-save/v1'
MAX_TICK=2**31-1


def _need(ok,msg):
    if not ok:
        raise ValueError(msg)


def _id(x):
    return type(x) is str and len(x)<=64 and ID.fullmatch(x) is not None


def _int(x,lo,hi):
    return type(x) is int and lo<=x<=hi


def _fields(x,fields):
    return type(x) is dict and x.keys()==set(fields.split())


def _digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=True,separators=(',',':'),
                                   allow_nan=False).encode('ascii')).hexdigest()


def _plan(plan):
    _need(_fields(plan,'gates hint_after') and _int(plan['hint_after'],1,3600)
          and type(plan['gates']) is list and 1<=len(plan['gates'])<=64,
          'Expected ordered tutorial gates and a hint delay.')
    gates=plan['gates']; ids=set(); events=set()
    for g in gates:
        _need(_fields(g,'id event hint assist') and all(_id(g[k]) for k in ('id','event','hint')) and
              (g['assist'] is None or _id(g['assist'])) and g['id'] not in ids and g['event'] not in events,
              'Invalid or repeated tutorial gate/event.')
        ids.add(g['id']); events.add(g['event'])
    return _digest(plan),gates,events


def _settings(settings):
    _need(_fields(settings,'captions reduced_motion assist') and all(type(v) is bool for v in settings.values()),
          'Accessibility and assist settings must be explicit booleans.')


def initial(plan,settings):
    pin,gates,_=_plan(plan)
    _settings(settings)
    return {'schema':STATE,'plan_sha256':pin,'settings':dict(settings),'next_gate':0,
            'last_tick':-1,'since_tick':0,'hint_shown':False,'complete':not gates}


def _check(state,pin,gates):
    _need(_fields(state,'schema plan_sha256 settings next_gate last_tick since_tick hint_shown complete')
          and state['schema']==STATE and state['plan_sha256']==pin
          and _int(state['next_gate'],0,len(gates)) and _int(state['last_tick'],-1,MAX_TICK)
          and _int(state['since_tick'],0,max(0,state['last_tick']))
          and type(state['hint_shown']) is bool and type(state['complete']) is bool
          and state['complete']==(state['next_gate']==len(gates))
          and (not state['hint_shown'] or not state['complete'])
          and (state['last_tick']>=0 or (state['next_gate']==0 and not state['hint_shown'])),
          'Onboarding state fields, plan pin or progress are invalid.')
    _settings(state['settings'])


def step(plan,state,observation):
    """Handle one ordered observed event/idle tick, never manufacture completion."""
    pin,gates,known=_plan(plan)
    _check(state,pin,gates)
    _need(_fields(observation,'tick event') and _int(observation['tick'],max(0,state['last_tick']),MAX_TICK)
          and (observation['event'] is None or _id(observation['event'])),
          'Expected an observed chronological runtime event or idle sample.')
    tick,event=observation['tick'],observation['event']
    next_={**state,'settings':dict(state['settings']),'last_tick':tick}
    cues=[]
    if state['complete']:
        return {'state':next_,'cues':cues}
    if state['last_tick']<0: next_['since_tick']=tick
    gate=gates[state['next_gate']]
    def cue(kind,code):
        cues.append({'tick':tick,'kind':kind,'id':code,'gate':gate['id'],
                     'caption':state['settings']['captions'],'reduced_motion':state['settings']['reduced_motion']})
    if event==gate['event']:
        cue('success','gate-passed')
        next_['next_gate']+=1
        next_['since_tick']=tick
        next_['hint_shown']=False
        next_['complete']=next_['next_gate']==len(gates)
        if next_['complete']:
            cue('success','tutorial-complete')
    else:
        if event in known:
            cue('error','out-of-order')
        if not state['hint_shown'] and tick-next_['since_tick']>=plan['hint_after']:
            cue('hint',gate['hint'])
            next_['hint_shown']=True
            if state['settings']['assist'] and gate['assist'] is not None:
                cue('assist',gate['assist'])
    return {'state':next_,'cues':cues}


def save(plan,state):
    pin,gates,_=_plan(plan)
    _check(state,pin,gates)
    body={'schema':SNAPSHOT,'state':{**state,'settings':dict(state['settings'])}}
    return {**body,'sha256':_digest(body)}


def resume(plan,envelope):
    _need(_fields(envelope,'schema state sha256') and envelope['schema']==SNAPSHOT,
          'Expected a versioned onboarding snapshot.')
    check=save(plan,envelope['state'])
    _need(check['sha256']==envelope['sha256'],'Onboarding snapshot checksum mismatch.')
    return check['state']
