"""Fixed-tick, integer reference controller for horizontal game feel."""
LIMIT=3600


def _need(ok,msg):
    if not ok:
        raise ValueError(msg)


def _int(v,lo,hi):
    return type(v) is int and lo<=v<=hi


def _toward(old,target,delta):
    return min(old+delta,target) if old<target else max(old-delta,target)


def simulate(profile,terrain,inputs):
    """Point-foot controller: horizontal step then downward one-way floor sweep."""
    keys={'max_speed','accel','decel','air_accel','gravity','jump_speed','max_fall',
          'coyote_ticks','buffer_ticks','curve'}
    _need(type(profile) is dict and profile.keys()==keys and profile['curve'] in ('linear','quadratic')
          and all(_int(profile[k],1,100000) for k in ('max_speed','accel','decel','air_accel','gravity','jump_speed','max_fall'))
          and all(_int(profile[k],0,60) for k in ('coyote_ticks','buffer_ticks')),
          'Invalid fixed-point motion profile.')
    _need(type(terrain) is dict and terrain.keys()=={'spawn','platforms'},'Invalid terrain fields.')
    spawn,platforms=terrain['spawn'],terrain['platforms']
    _need(type(spawn) in (list,tuple) and len(spawn)==2 and all(_int(v,-1000000,1000000) for v in spawn)
          and type(platforms) is list and 1<=len(platforms)<=64,'Invalid spawn or platform budget.')
    names=set()
    for p in platforms:
        _need(type(p) is dict and p.keys()=={'id','x0','x1','y'} and type(p['id']) is str
              and 1<=len(p['id'])<=64 and p['id'].isascii() and p['id'].isprintable() and p['id'] not in names
              and all(_int(p[k],-1000000,1000000) for k in ('x0','x1','y')) and p['x0']<p['x1'],
              'Invalid platform parameters.')
        names.add(p['id'])
    floors=sorted(platforms,key=lambda p:(-p['y'],p['id']))
    _need(type(inputs) is list and 1<=len(inputs)<=LIMIT and all(type(row) is dict and row.keys()=={'x','jump'}
          and _int(row['x'],-1000,1000) and type(row['jump']) is bool for row in inputs),'Invalid input snapshot stream.')

    def floor_at(px,upper,lower):
        return next((p for p in floors if p['x0']<=px<p['x1'] and lower<=p['y']<=upper),None)
    x,y=spawn; vx=vy=0
    support=floor_at(x,y,y)
    coyote_until=-1; pending=None; held=False; frames=[]; events=[]
    for tick,control in enumerate(inputs):
        if pending is not None and tick>pending+profile['buffer_ticks']:
            pending=None
        rising=control['jump'] and not held
        held=control['jump']
        if rising:
            pending=tick
        before=support
        target=control['x']
        magnitude=abs(target)
        if profile['curve']=='quadratic':
            magnitude=magnitude*magnitude//1000
        target=(magnitude*profile['max_speed']//1000)*(-1 if target<0 else 1)
        rate=(profile['decel'] if abs(target)<abs(vx) or target*vx<0 else profile['accel']) if support else profile['air_accel']
        vx=_toward(vx,target,rate)
        jumping=False
        if pending is not None and (support or tick<=coyote_until):
            kind='buffered' if pending<tick and support else 'grounded' if support else 'coyote'
            events.append({'tick':tick,'type':'jump','source':kind,'pressed_at':pending})
            pending=None; coyote_until=-1; support=None; vy=profile['jump_speed']; jumping=True
        x+=vx
        if support and not (support['x0']<=x<support['x1']):
            support=floor_at(x,y,y)
            if support is None:
                coyote_until=tick+profile['coyote_ticks']
                events.append({'tick':tick,'type':'left_platform','platform':before['id']})
        if support:
            vy=0
        else:
            if not jumping:
                vy=max(-profile['max_fall'],vy-profile['gravity'])
            next_y=y+vy
            landing=floor_at(x,y,next_y) if vy<0 else None
            if landing:
                y=landing['y']; vy=0; support=landing; coyote_until=-1
                events.append({'tick':tick,'type':'land','platform':landing['id']})
                if pending is not None and profile['buffer_ticks'] and tick<=pending+profile['buffer_ticks']:
                    events.append({'tick':tick,'type':'jump','source':'buffered','pressed_at':pending})
                    vy=profile['jump_speed']; pending=None; support=None
            else:
                y=next_y
        frames.append({'tick':tick,'position':[x,y],'velocity':[vx,vy],'grounded':support is not None,
                       'support':support['id'] if support else None,
                       'coyote_remaining':max(0,coyote_until-tick),
                       'buffer_remaining':max(0,pending+profile['buffer_ticks']-tick) if pending is not None else 0})
    return {'schema':'mossrail.studio-feel-motion/v1','frames':frames,'events':events,
            'collision':'point-foot-axis-separated-one-way-platforms','clock':'fixed-integer-ticks'}
