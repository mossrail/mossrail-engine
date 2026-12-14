"""Integer movement intents; support and collision are resolved by the course."""
from math import isqrt

def scale(vec,limit):
    length2=sum(v*v for v in vec)
    if not length2 or length2<=limit*limit:
        return tuple(vec)
    norm=isqrt(length2<<20)
    result=tuple((-1 if v<0 else 1) * (abs(v)*limit*1024//norm) for v in vec)
    if limit>0 and not any(result):
        chosen=max(range(len(vec)),key=lambda i:abs(vec[i]))
        return tuple((1 if vec[i]>0 else -1) if i==chosen else 0 for i in range(len(vec)))
    return result

def target(axes,speed):
    return scale(tuple(x*speed for x in axes),speed)

def steer(current,want,limit):
    ds=scale(tuple(a-b for a,b in zip(want,current)),limit)
    return tuple(a+b for a,b in zip(current,ds))

def intent(state, command, profile, context):
    mode=profile['mode']
    x,y,z=(command[k] for k in 'xyz')
    vx,vy,vz=state['velocity']
    if mode=='side':
        z=vz=0
    elif mode=='isometric':
        x,z=x-z,x+z
    flat=(vx,vz)
    directed=x!=0 or z!=0
    lx,lz=state['look']
    fallback=(lx-lz,lx+lz) if mode=='isometric' else (lx,lz)
    facade=(x,z) if directed else fallback
    speed=profile['run'] if 'run' in command['buttons'] else profile['walk']
    accel,brake=profile['accel'],profile['brake']
    b=set(command['buttons'])
    grounded=state['grounded']
    wall=context['wall']
    wx,wz=(wall,0) if context.get('wall_axis','x')=='x' else (0,wall)

    if mode=='flight' or context['water']:
        swim=mode!='flight'
        vector=target((x,y,z),profile['swim'] if swim else speed)
        return (*steer((vx,vy,vz),vector,accel if any(vector) else brake),'swim' if swim else 'flight')
    if context['ladder'] and (y or 'climb' in b) and 'jump' not in b:
        nx,nz=steer(flat,(0,0),brake)
        return nx,y*profile['climb'],nz,'climb'
    if context['grapple'] is not None and 'grab' in b:
        px,py,pz=state['pos']
        ax,ay,az=context['grapple']
        return (*scale((ax-px,ay-py,0 if mode=='side' else az-pz),profile['run']),'grapple')
    jump='jump' in b or state['jump_buffer']>0
    if jump and wall and not grounded and not state['coyote']:
        push=profile['wall_jump']
        return -wx*push,profile['jump'],-wz*push,'wall_jump'

    low=bool(b&{'crouch','slide'})
    if low:
        speed=max(1,profile['walk']//2)
    nx,nz=flat
    if grounded and 'slide' in b and abs(vx)+abs(vz)>speed:
        nx,nz=steer(flat,(0,0),max(1,brake//4))
        label='slide'
    elif directed:
        nx,nz=steer(flat,target((x,z),speed),accel if grounded else profile['air_accel'])
        label='airborne' if not grounded else 'crouch' if low else 'run' if 'run' in b else 'walk'
    elif grounded:
        nx,nz=steer(flat,(0,0),brake)
        label='crouch' if low else 'brake' if vx or vz else 'idle'
    else:
        label='airborne'

    if context['ledge'] and b&{'mantle','vault'}:
        vault='vault' in b
        nx,nz=target(facade,profile['run'] if vault else profile['walk'])
        return nx,max(1,profile['jump']*(3 if vault else 4)//4),nz,'vault' if vault else 'mantle'
    if jump and (grounded or state['coyote']>0):
        return nx,profile['jump'],nz,'jump' if grounded else 'coyote_jump'
    ny=0 if grounded else max(-profile['max_fall'],vy-profile['gravity'])
    if 'dash' in b:
        nx,nz=target(facade,profile['dash'])
        return nx,0,nz,'dash'
    if not grounded and wall and ny<0 and x*wx+z*wz>0:
        ny=max(ny,-max(1,profile['max_fall']//4))
        label='wall_slide'
    return nx,ny,nz,label
