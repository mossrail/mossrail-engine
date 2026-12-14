"""Bounded linear chunk tour and content-pinned persistence of local edits."""
from bisect import bisect_right
import hashlib
import json
import re

ID=re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z')
PIN=re.compile(r'[0-9a-f]{64}\Z')
SCHEMA='mossrail.studio-world-tour-state/v1'


def _need(ok,msg):
    if not ok:
        raise ValueError(msg)


def _id(x):
    return type(x) is str and len(x)<=64 and ID.fullmatch(x) is not None


def _int(x,lo,hi):
    return type(x) is int and lo<=x<=hi


def _value(x):
    return (x is None or type(x) is bool or _int(x,-2**53+1,2**53-1)
            or type(x) is str and len(x)<=256 and all(ord(c)>=32 and not 0xD800<=ord(c)<=0xDFFF for c in x))


def _hash(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=True,separators=(',',':'),
                                     allow_nan=False).encode('ascii')).hexdigest()


def _world(chunks):
    _need(type(chunks) is list and 1<=len(chunks)<=256,'Invalid world chunk count.')
    names=set(); previous=None
    for row in chunks:
        _need(type(row) is dict and row.keys()=={'id','start','end'} and _id(row['id']) and row['id'] not in names
              and _int(row['start'],-10**9,10**9) and _int(row['end'],row['start']+1,10**9)
              and (previous is None or row['start']==previous),'Chunks must be distinct, ordered and contiguous.')
        names.add(row['id']); previous=row['end']
    return _hash(chunks),names


def _state(state,names):
    _need(type(state) is dict and len(state)<=len(names) and state.keys()<=names,'Unknown persisted chunk.')
    count=0
    for values in state.values():
        _need(type(values) is dict and len(values)<=128 and all(_id(k) and _value(v) for k,v in values.items()),
              'Invalid chunk edit values.')
        count+=len(values)
    _need(count<=4096,'Persisted edit budget exceeded.')
    return {k:dict(sorted(v.items())) for k,v in sorted(state.items())}


def encode_state(chunks,state):
    world,names=_world(chunks)
    body={'schema':SCHEMA,'world_sha256':world,'edits':_state(state,names)}
    return {**body,'sha256':_hash(body)}


def decode_state(chunks,snapshot):
    world,names=_world(chunks)
    _need(type(snapshot) is dict and snapshot.keys()=={'schema','world_sha256','edits','sha256'}
          and snapshot['schema']==SCHEMA and snapshot['world_sha256']==world and
          type(snapshot['sha256']) is str and PIN.fullmatch(snapshot['sha256']),'Snapshot world identity does not match.')
    state=_state(snapshot['edits'],names)
    body={'schema':SCHEMA,'world_sha256':world,'edits':state}
    _need(_hash(body)==snapshot['sha256'],'Snapshot SHA-256 does not match.')
    return state


def tour(chunks,positions,*,capacity=3,lookahead=1,edits=None,snapshot=None):
    """Atomic per-tick residency; speculative neighbors cannot displace current chunk."""
    world,names=_world(chunks)
    _need(_int(capacity,1,16) and _int(lookahead,0,16) and type(positions) is list and 1<=len(positions)<=4096
          and all(_int(x,chunks[0]['start'],chunks[-1]['end']-1) for x in positions),
          'Invalid position stream or resident budget.')
    state={} if snapshot is None else decode_state(chunks,snapshot)
    starts=[r['start'] for r in chunks]; ids=[r['id'] for r in chunks]
    route=[bisect_right(starts,x)-1 for x in positions]
    _need(all(abs(a-b)<=1 for a,b in zip(route,route[1:])),'Tour cannot silently skip an intermediate chunk.')
    rows=[] if edits is None else edits
    _need(type(rows) is list and len(rows)<=4096,'Edit journal exceeds limits.')
    by_tick={}; used=set()
    for row in rows:
        _need(type(row) is dict and row.keys()=={'tick','chunk','key','value'} and _int(row['tick'],0,len(route)-1)
              and row['chunk']==ids[route[row['tick']]] and _id(row['key']) and _value(row['value']),
              'An edit must be attached to the current authored chunk and tick.')
        key=row['tick'],row['chunk'],row['key']
        _need(key not in used,'Duplicate same-tick edit.')
        used.add(key); by_tick.setdefault(row['tick'],[]).append(row)
    resident=set(); seen=set(); frames=[]; journal=[]; direction=1; total_key_count=sum(map(len,state.values()))
    for tick,index in enumerate(route):
        if tick and positions[tick]!=positions[tick-1]:
            direction=1 if positions[tick]>positions[tick-1] else -1
        current=ids[index]
        wanted={current}
        for n in range(1,min(lookahead,capacity-1)+1):
            i=index+direction*n
            if 0<=i<len(ids): wanted.add(ids[i])
        loaded=sorted(wanted-resident); unloaded=sorted(resident-wanted)
        revisited=current in seen and (not tick or index!=route[tick-1])
        resident=wanted; seen.add(current)
        for row in sorted(by_tick.get(tick,[]),key=lambda r:r['key']):
            chunk=state.setdefault(current,{})
            key=row['key']; next_value=row['value']
            if key not in chunk:
                total_key_count+=1
                _need(len(chunk)<128 and total_key_count<=4096,'Persisted edit budget exceeded.')
            journal.append({'tick':tick,'chunk':current,'key':key,'before_present':key in chunk,
                            'before':chunk.get(key),'after':next_value})
            chunk[key]=next_value
        # Full visible edits only for boundary/revisit/mutation observations to bound trace size.
        visible=state.get(current,{})
        frames.append({'tick':tick,'x':positions[tick],'chunk':current,'resident':sorted(resident),
                       'loaded':loaded,'unloaded':unloaded,'revisited':revisited,
                       'visible_sha256':_hash(visible),'visible_count':len(visible)})
    return {'schema':'mossrail.studio-world-tour/v1','world_sha256':world,'frames':frames,'journal':journal,
            'snapshot':encode_state(chunks,state),'capacity':capacity,'peak_resident':max(len(r['resident']) for r in frames),
            'required_chunk_always_resident':True}
