"""Bridge a fixed native engine telemetry entry point into ordinary component transactions."""
from hashlib import sha256
import subprocess
from mossrail_components_common import require,key
from mossrail_document import Fault,decode

def bind(engine,rows,instances):
    code='MR_COMPONENT_NATIVE'
    require(type(rows) is dict and rows.keys()=={'character','camera','mode'} and key(rows['character']) and
            key(rows['camera']) and type(rows['mode']) is str and rows['mode'] in ('first','third','top','isometric'),
            'Invalid native character/camera binding.',code)
    char,cam=rows['character'],rows['camera']
    require(char in instances and cam in instances and instances[char]['kind']=='character' and
            instances[cam]['kind']=='camera' and char in instances[cam]['needs'],'Binding requires character and camera dependency.',code)
    try:
        result=subprocess.run([str(engine),'runtime-check'],capture_output=True,timeout=12,check=True,
                              env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    except (OSError,subprocess.SubprocessError):
        raise Fault(code,'Trusted Mossrail native runtime-check failed.') from None
    require(len(result.stdout)<=128*1024 and not result.stderr,'Native telemetry exceeds the expected contract.',code)
    frames=decode(result.stdout)
    require(type(frames) is list and 1<=len(frames)<=120,'Native telemetry has an invalid frame count.',code)
    commands=[]
    for index,row in enumerate(frames):
        world=row.get('world') if type(row) is dict else None
        require(type(world) is list and len(world)==2 and
                all(type(v) in (int,float) and -100000<=v<=100000 and int(v)==v for v in world),
                'Native probe is not on the integer component grid.',code)
        x,z=map(int,world)
        commands.append({'ops':[{'id':char,'action':'move','args':{'x':x,'z':z}},
                         {'id':cam,'action':'follow' if index==0 else 'update',
                          'args':{'target':char,'mode':rows['mode']} if index==0 else {}}]})
    return {'sample_count':len(frames),'telemetry_sha256':sha256(result.stdout).hexdigest(),
            'last_position':[x,0,z],'source':'engine runtime-check'},commands
