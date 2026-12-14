"""Deterministic camera presets for the kinematic controller."""
from mossrail_document import Fault

CARDINALS={(1,0),(-1,0),(0,1),(0,-1)}
MODES={'side','top','isometric','first_person','third_person','flight'}

def camera(mode,pos,velocity,look):
    if mode not in MODES or tuple(look) not in CARDINALS or len(pos)!=3 or len(velocity)!=3 or any(
       type(n) is not int for n in (*pos,*velocity,*look)):
        raise Fault('MR_CONTROLLER_CAMERA','Expected a valid mode and integer camera vectors.')
    px,py,pz=pos
    vy=velocity[1]
    x,z=look
    if mode=='side':
        eye,direction=(px,py+30,pz+160),(0,0,-1)
    elif mode=='top':
        eye,direction=(px,py+200,pz),(0,-1,0)
    elif mode=='isometric':
        eye,direction=(px+140,py+140,pz-140),(-1,-1,1)
    elif mode=='first_person':
        eye,direction=(px,py+52,pz),(8*x,-1,8*z)
    elif mode=='third_person':
        eye,direction=(px-128*x,py+100,pz-128*z),(4*x,-1,4*z)
    else:
        eye,direction=(px-192*x,py+144,pz-192*z),(8*x,(vy>0)-(vy<0),8*z)
    return {'position':list(eye),'direction':list(direction)}
