"""Summarize independent native lanes without assuming shared-world collisions."""
import re
from mossrail_document import Fault

def race(lanes,ticks):
    def need(ok):
        if not ok:
            raise Fault('MR_SIM_TELEMETRY','Inconsistent native race telemetry.')
    need(type(ticks) is int and 1<=ticks<=600 and type(lanes) is dict and 1<=len(lanes)<=8 and
         all(type(k) is str and re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{0,47}',k) for k in lanes))
    summaries={};recorded={}
    for name,lane in sorted(lanes.items()):
        rows=lane.get('frames') if type(lane) is dict else None
        need(type(rows) is list and len(rows)==ticks)
        counts=dict(goal=0,coin=0,jump=0)
        first=None;track=[]
        for tick,row in enumerate(rows):
            need(type(row) is dict and type(row.get('frame')) is int and row['frame']==tick
                 and type(row.get('goal')) is bool and type(row.get('events')) is list)
            seen=False
            for evt in row['events']:
                need(type(evt) is dict and type(evt.get('type')) is str)
                typ=evt['type']
                if typ in counts:
                    counts[typ]+=1
                seen=seen or typ=='goal'
            if seen and first is None:
                first=tick
            entities=row.get('entities')
            actor=entities[0] if type(entities) is list and entities and type(entities[0]) is dict else {}
            pivot=actor.get('pivot')
            track.append(pivot[:] if type(pivot) is list and len(pivot)==2 and all(type(v) is int for v in pivot) else None)
        summaries[name]={'events':counts,'goal':first is not None,'first_goal_tick':first,'frames':ticks}
        recorded[name]=track
    order=sorted((row['first_goal_tick'],name) for name,row in summaries.items() if row['goal'])
    overlap=[]
    for tick in range(ticks):
        points={}
        for name,track in recorded.items():
            point=track[tick]
            if point is not None:
                points.setdefault(tuple(point),[]).append(name)
        overlap.extend({'tick':tick,'pivot':list(xy),'lanes':names}
                       for xy,names in sorted(points.items()) if len(names)>1)
    return {'lanes':summaries,'finish_order':[name for _,name in order],
            'uncompleted':[name for name,row in summaries.items() if not row['goal']],
            'ticks':ticks,'ghost_overlaps':overlap,'coordinates_observed':{n:sum(p is not None for p in track)
                                                                          for n,track in recorded.items()},
            'world_model':'independent-worlds','ghost_overlap_model':'equal-player-pivot-not-collision'}
