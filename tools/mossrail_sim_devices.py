"""Normalize bounded virtual snapshots without touching OS input devices."""
from mossrail_document import Fault

KEYS=('left','right','up','down','jump','interact')
DEVICES={'keyboard','virtual','touch','gamepad','mouse'}

def need(ok,message):
    if not ok:
        raise Fault('MR_SIM_DEVICES',message)

def integer(value,lo,hi):
    return type(value) is int and lo<=value<=hi

def state_for(device,state):
    if device in ('keyboard','virtual','touch'):
        need(type(state) is list and len(state)<=len(KEYS)
             and all(type(k) is str and k in KEYS for k in state) and len(set(state))==len(state),
             'Expected distinct virtual key or touch-zone names.')
        return set(state)
    if device=='gamepad':
        x,y,jump,use,bound,cut='x','y','a','b',1000,500
    else:
        x,y,jump,use,bound,cut='dx','dy','secondary','primary',4096,1
    need(type(state) is dict and state.keys()=={x,y,jump,use} and
         integer(state[x],-bound,bound) and integer(state[y],-bound,bound) and
         type(state[jump]) is bool and type(state[use]) is bool,
         'Expected bounded virtual axes and Boolean buttons.')
    tests=(state[x]<=-cut,state[x]>=cut,state[y]<=-cut,state[y]>=cut,state[jump],state[use])
    return {k for k,pressed in zip(KEYS,tests) if pressed}

def packet(frame,held):
    present=set().union(*held.values())
    for a,b in (('left','right'),('up','down')):
        if a in present and b in present:
            present.difference_update((a,b))
    return {'frame':frame,'keys':[k for k in KEYS if k in present]}

def normalize(events,ticks):
    """Emit a complete union snapshot for each authored frame, including repeats."""
    need(integer(ticks,1,3600) and type(events) is list and len(events)<=4096,
         'Expected bounded tick count and at most 4096 device events.')
    out=[];held={};updated=set();frame=-1
    for row in events:
        need(type(row) is dict and row.keys()=={'frame','device','state'} and
             integer(row['frame'],max(0,frame),ticks-1) and type(row['device']) is str
             and row['device'] in DEVICES,'Invalid or out-of-order virtual device snapshot.')
        at,device=row['frame'],row['device']
        if at!=frame:
            if frame>=0:
                out.append(packet(frame,held))
            frame=at
            updated.clear()
        need(device not in updated,'A device may report only one snapshot per frame.')
        updated.add(device)
        held[device]=state_for(device,row['state'])
    if frame>=0:
        out.append(packet(frame,held))
    return out
