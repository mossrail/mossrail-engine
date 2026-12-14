"""Small authored blend spaces and deterministic motion feature matching."""
import math
import re

from mossrail_anim3d_blend import blend

ID=re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z')


def _need(ok,message):
    if not ok:
        raise ValueError(message)


def _id(x):
    return type(x) is str and len(x)<=64 and ID.fullmatch(x) is not None


def _num(x,lo=-100000,hi=100000):
    return type(x) in (int,float) and lo<=x<=hi


def _vec(v,n):
    return type(v) in (tuple,list) and len(v)==n and all(_num(x) for x in v)


def bilinear(bounds,point,corners):
    _need(_vec(bounds,4) and _vec(point,2) and type(corners) is dict
          and corners.keys()=={'sw','se','nw','ne'} and all(map(_id,corners.values())),
          'Expected an explicit rectangular four-corner space.')
    x0,y0,x1,y1=bounds
    _need(x1-x0>=1e-8 and y1-y0>=1e-8, 'Blend space bounds must be ordered and distinct.')
    x=min(1,max(0,(point[0]-x0)/(x1-x0)))
    y=min(1,max(0,(point[1]-y0)/(y1-y0)))
    result={}
    for key,w in zip(('sw','se','nw','ne'),((1-x)*(1-y),x*(1-y),(1-x)*y,x*y)):
        clip=corners[key]
        result[clip]=result.get(clip,0)+w
    denom=math.fsum(result.values())
    return {k:v/denom for k,v in sorted(result.items())}


def blend_pose(poses,weights):
    """Deterministic lexically folded shortest-arc spherical interpolation."""
    _need(type(poses) is dict and type(weights) is dict and 1<=len(weights)<=4
          and weights.keys()<=poses.keys() and all(_id(k) and _num(v,0,1) for k,v in weights.items()),
          'Expected weighted named pose inputs.')
    total=math.fsum(weights.values())
    _need(abs(total-1)<=1e-8,'Pose weights must be normalized.')
    out=None; accumulated=0.0; bones=None
    for key,weight in sorted(weights.items()):
        pose=poses[key]
        _need(type(pose) is dict and 1<=len(pose)<=256,'Each pose needs bounded local bone transforms.')
        if bones is None: bones=pose.keys()
        _need(pose.keys()==bones,'All blend poses must share exact bone IDs.')
        for name,t in pose.items():
            _need(_id(name) and type(t) is dict and t.keys()=={'translation','rotation','scale'}
                  and _vec(t['translation'],3) and _vec(t['rotation'],4)
                  and .99<=math.hypot(*t['rotation'])<=1.01 and _vec(t['scale'],3)
                  and min(t['scale'])>0,'Invalid local TRS or unnormalized quaternion.')
        if weight:
            out=blend(pose,pose,0) if out is None else blend(out,pose,weight/(accumulated+weight))
            accumulated+=weight
    return out


def match(desired,candidates,weights=None):
    """Rank by weighted mean squared trajectory error + squared velocity error."""
    _need(type(desired) is dict and desired.keys()=={'trajectory','velocity'} and
          type(desired['trajectory']) is list and 1<=len(desired['trajectory'])<=32,
          'Expected desired future trajectory and velocity.')
    length=len(desired['trajectory'])
    def valid(row):
        return (type(row['trajectory']) is list and len(row['trajectory'])==length and
                all(_vec(p,2) for p in row['trajectory']) and _vec(row['velocity'],2))
    _need(valid(desired) and type(candidates) is list and 1<=len(candidates)<=2048,
          'Invalid motion features or candidate count.')
    weights={'trajectory':1,'velocity':1} if weights is None else weights
    _need(type(weights) is dict and weights.keys()=={'trajectory','velocity'} and
          all(_num(x,0,100000) for x in weights.values()) and any(weights.values()),'Invalid feature weights.')
    total=math.fsum(weights.values()); used={k:weights[k]/total for k in sorted(weights)}
    rows=[]; seen=set()
    def sq(a,b): return math.fsum((x-y)**2 for x,y in zip(a,b))
    for row in candidates:
        _need(type(row) is dict and row.keys()=={'id','frame','trajectory','velocity'} and _id(row['id'])
              and type(row['frame']) is int and 0<=row['frame']<=1000000 and valid(row),
              'Invalid clip/frame motion candidate.')
        key=(row['id'],row['frame'])
        _need(key not in seen,'Duplicate motion candidate.')
        seen.add(key)
        t=math.fsum(sq(a,b) for a,b in zip(desired['trajectory'],row['trajectory']))/length
        v=sq(desired['velocity'],row['velocity'])
        rows.append({'id':key[0],'frame':key[1],'score':used['trajectory']*t+used['velocity']*v,
                     'trajectory_error':t,'velocity_error':v})
    rows.sort(key=lambda row:(row['score'],row['id'],row['frame']))
    return {'selected':dict(rows[0]),'ranking':rows,'weights':used}


def transition(tick,duration):
    _need(type(tick) is int and 0<=tick<=1000000 and type(duration) is int and 1<=duration<=3600,
          'Invalid transition ticks.')
    t=min(1.,tick/duration)
    return {'alpha':t*t*(3-2*t),'derivative_per_tick':6*t*(1-t)/duration,'finished':tick>=duration}
