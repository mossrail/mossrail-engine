"""Deterministic 2D/3D kinematic controller course and telemetry API."""
from mossrail_controller_collision import overlaps, sweep
from mossrail_controller_world import validate as validate_world, boxes, zone, ramp_floor
from mossrail_document import decode, fail

MODES={'side','top','isometric','first_person','third_person','flight'}
BUTTONS={'run','crouch','slide','dash','jump','grab','climb','mantle','vault'}
DEFAULT={'walk':20,'run':34,'accel':8,'brake':10,'air_accel':4,'jump':38,'gravity':6,
         'swim':13,'climb':14,'dash':64,'max_fall':80,'wall_jump':32}
SETTINGS={'schema','mode','start','world','inputs'}
REQUIRED={'repeat'}
INPUT={'repeat','x','y','z','buttons','root_motion','knockback'}
HALF,HEIGHT,LOW,STEP=16,60,36,16
MAX_FRAMES=1800
MAX_UNIT=1_000_000
JUMPS={'jump','coyote_jump','wall_jump','mantle','vault'}

def need(ok,message,code='MR_CONTROLLER_COURSE'):
    if not ok:
        fail(code,message)

def integer(v,lo,hi):
    return type(v) is int and lo<=v<=hi

def vec(value,limit):
    return type(value) in (tuple,list) and len(value)==3 and all(integer(v,-limit,limit) for v in value)

def add(a,b):
    return tuple(x+y for x,y in zip(a,b))

def validate(raw):
    need(type(raw) is dict and SETTINGS<=raw.keys()<=SETTINGS|{'profile'}
         and raw['schema']=='mossrail.controller-course/v1' and type(raw['mode']) is str
         and raw['mode'] in MODES and vec(raw['start'],MAX_UNIT),
         'Expected a controller course with a valid mode and initial feet position.')
    custom=raw.get('profile',{})
    need(type(custom) is dict and set(custom)<=DEFAULT.keys() and
         all(integer(v,1,512) for v in custom.values()),'Invalid bounded controller profile.')
    profile={**DEFAULT,**custom,'mode':raw['mode']}
    world=validate_world(raw['world'])
    commands=[]
    limit=0
    need(type(raw['inputs']) is list and 1<=len(raw['inputs'])<=300,'Invalid bounded input blocks.')
    for row in raw['inputs']:
        need(type(row) is dict and REQUIRED<=row.keys()<=INPUT and integer(row['repeat'],1,300),
             'Invalid input repetition.')
        typed={**{'x':0,'y':0,'z':0,'buttons':[],'root_motion':[0,0,0],'knockback':[0,0,0]},**row}
        buttons=typed['buttons']
        need(all(integer(typed[k],-1,1) for k in ('x','y','z')) and type(buttons) is list
             and len(buttons)<=len(BUTTONS) and all(type(k) is str and k in BUTTONS for k in buttons)
             and len(set(buttons))==len(buttons) and vec(typed['root_motion'],512) and vec(typed['knockback'],512),
             'Invalid controller input, action name, or external motion.')
        limit+=row['repeat']
        need(limit<=MAX_FRAMES,'Course exceeds 1800 frames.','MR_CONTROLLER_BUDGET')
        commands.append(typed)
    return world,profile,tuple(raw['start']),commands


def support(p,height,colliders):
    target, contacts=sweep(p,HALF,height,(0,-1,0),colliders)
    down=contacts.get('y')
    return down if target==p and down is not None and down['normal']==1 else None


def ndir(value):
    return (value>0)-(value<0)


def near_wall(p,height,colliders,look,mode):
    dirs=[(0,look[0] or 1)] if mode=='side' else sorted([(0,look[0]),(2,look[1])],key=lambda p:-abs(p[1]))
    for axis,direction in dirs:
        if direction:
            delta=[0,0,0];delta[axis]=direction*4
            contact=sweep(p,HALF,height,delta,colliders)[1].get('x' if axis==0 else 'z')
            if contact:
                lid=next(b for b in colliders if b['id']==contact['id'])
                return direction,('x' if axis==0 else 'z'),lid
    return 0,'x',None


def try_step(p,height,delta,colliders,contacts,action):
    horizontal=(delta[0],0,delta[2])
    if not contacts.keys() & {'x','z'} or not any(horizontal) or delta[1]>0 or action in JUMPS:
        return None
    raised=(p[0],p[1]+STEP,p[2])
    lift=sweep(p,HALF,height,(0,STEP,0),colliders)
    if lift[0]!=raised:
        return None
    target,c=sweep(raised,HALF,height,horizontal,colliders)
    if c:
        return None
    low,g=sweep(target,HALF,height,(0,-(STEP+1),0),colliders)
    if 'y' not in g or low[1]<p[1]:
        return None
    return low,g


def traverse_ledge(p,height,colliders,ledge,wall,axis,action,run):
    """Sweep up, over the edge, and onto the ledge or through the vault."""
    lift=ledge['hi'][1]-p[1]+(4 if action=='mantle' else 20)
    raised,c=sweep(p,HALF,height,(0,lift,0),colliders)
    if 'y' in c:
        return None
    index=0 if axis=='x' else 2
    face=ledge['lo'][index] if wall>0 else ledge['hi'][index]
    beyond=face+wall*(min(HALF,max(3,(ledge['hi'][index]-ledge['lo'][index])//2))
                      if action=='mantle' else HALF+run)
    delta=[0,0,0];delta[index]=beyond-raised[index]
    crossed,c=sweep(raised,HALF,height,delta,colliders)
    if axis in c:
        return None
    if action=='vault':
        return crossed,c
    landed, floor=sweep(crossed,HALF,height,(0,-4,0),colliders)
    if floor.get('y',{}).get('id')==ledge['id']:
        return landed,floor
    return None


def solve(raw):
    from mossrail_controller_camera import camera
    from mossrail_controller_modes import intent
    world,profile,p,commands=validate(raw)
    mode=profile['mode']
    initial=boxes(world,0)
    need(not overlaps(p,HALF,HEIGHT,initial),'Initial character overlaps a solid.','MR_CONTROLLER_OVERLAP')
    carry=support(p,HEIGHT,initial)
    grounded=carry is not None or ramp_floor(world,p,0) is not None
    look=(1,0) if mode=='side' else (0,1)
    velocity=(0,0,0)
    height=HEIGHT
    coyote=0
    buffer=0
    held=False
    held_actions=set()
    frames=[]
    for command in commands:
        for _ in range(command['repeat']):
            tick=len(frames)+1
            terrain=boxes(world,tick)
            if carry is not None and any(carry['velocity']):
                p,_=sweep(p,HALF,height,carry['velocity'],[b for b in terrain if b['id']!=carry['id']])
            need(not overlaps(p,HALF,height,terrain),'A moving solid trapped the character.','MR_CONTROLLER_CRUSH')
            wants_low=bool({'slide','crouch'} & set(command['buttons']))
            height=LOW if wants_low or overlaps(p,HALF,HEIGHT,terrain) else HEIGHT
            if command['x'] or command['z'] and mode!='side':
                look=(command['x'],0) if command['x'] else (0,command['z'])
            if grounded:
                coyote=4
            jumping='jump' in command['buttons']
            if jumping and not held:
                buffer=5
            held=jumping
            once={'dash','mantle','vault'}
            jump_cmd={**command,'buttons':[b for b in command['buttons'] if b!='jump' and
                       (b not in once or b not in held_actions)]}
            held_actions=set(command['buttons'])
            if buffer:
                jump_cmd['buttons'].append('jump')
            wall,wall_axis,ledge_box=near_wall(p,height,terrain,look,mode)
            ledge=ledge_box is not None and STEP<ledge_box['hi'][1]-p[1]<=2*HEIGHT
            anchor=zone(world,p,'grapple')
            context={'water':zone(world,p,'water') is not None,'ladder':zone(world,p,'ladder') is not None,
                     'grapple':tuple((a+b)//2 for a,b in zip(anchor['lo'],anchor['hi'])) if anchor else None,
                     'wall':wall,'wall_axis':wall_axis,'ledge':ledge}
            state={'pos':p,'velocity':velocity,'grounded':grounded,'mode':mode,
                   'coyote':coyote,'jump_buffer':buffer,'look':look}
            vx,vy,vz,action=intent(state,jump_cmd,profile,context)
            if action in JUMPS:
                coyote=buffer=0
            velocity=(vx,vy,0 if mode=='side' else vz)
            extra=add(command['root_motion'],command['knockback'])
            if mode=='side':
                extra=extra[:2]+(0,)
            delta=add(velocity,extra)
            before=p
            traversal=traverse_ledge(p,height,terrain,ledge_box,wall,wall_axis,action,profile['run']) if action in {
                'mantle','vault'} and ledge else None
            if traversal is not None:
                p,contacts=traversal
            else:
                p,contacts=sweep(p,HALF,height,delta,terrain)
                if action in {'mantle','vault'}:
                    action='ledge_blocked'
            if grounded:
                stepped=try_step(before,height,delta,terrain,contacts,action)
                if stepped:
                    p,contacts=stepped
                    action='step'
            if mode!='flight' and action not in JUMPS|{'swim','climb','flight','grapple'} and delta[1]<=0:
                ramp=ramp_floor(world,p,STEP+abs(delta[1]))
                if ramp and ramp[0]<=before[1]+STEP and (delta[1]<0 or grounded or ramp[0]==p[1]):
                    destination=(p[0],ramp[0],p[2])
                    if not overlaps(destination,HALF,height,terrain):
                        p=destination
                        contacts['y']={'id':ramp[1],'normal':1,'velocity':[0,0,0]}
            floor=contacts.get('y')
            if floor is not None and floor['normal']==1 and floor['id'] not in {r['id'] for r in world['ramps']}:
                floor=support(p,height,terrain)
                if floor is None:
                    contacts.pop('y',None)
            if floor is None and delta[1]<=0:
                floor=support(p,height,terrain)
                if floor is not None:
                    contacts['y']=floor
            grounded=floor is not None and floor['normal']==1 and action not in (JUMPS-{'mantle'})|{'flight','grapple'}
            carry=floor if grounded else None
            velocity=tuple(0 if axis in contacts else v for axis,v in zip('xyz',velocity))
            frames.append({'tick':tick,'pos':list(p),'velocity':list(velocity),'action':action,
                           'grounded':grounded,'contacts':contacts,'shape_height':height,
                           'camera':camera(mode,p,velocity,look)})
            coyote=max(0,coyote-1)
            buffer=max(0,buffer-1)
    return {'schema':'mossrail.controller-report/v1','mode':mode,'frames':frames}


def run(workspace,course):
    return solve(decode(workspace.read(course,256*1024)[0]))
