"""Native headless simulation of isolated race lanes with virtual input transport."""
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
import tempfile
from time import monotonic

from asset_inventory import InventoryError
from mossrail_document import Fault, address, decode, encode, fail
import mossrail_project_kit as kit
import replay_capsule as capsule

SCHEMA='mossrail.gameplay-sim/v1'
ID=re.compile(r'[A-Za-z][A-Za-z0-9_.-]{0,47}\Z')
MAX_REPORT=16*1024**2
MAX_WORK=4800

def need(ok,message,code='MR_SIM_PLAN'):
    if not ok:
        fail(code,message)

def int_in(v,lo,hi):
    return type(v) is int and lo<=v<=hi

def playback(ops,ticks):
    """Expand a presentation plan into visits to already simulated frames."""
    need(type(ops) is list and 1<=len(ops)<=64,'Expected a bounded playback plan.')
    now=0;rows=[]
    def visit(dest, op, rate=None):
        nonlocal now
        need(0<=dest<ticks and len(rows)<256,'Playback leaves the trace or exceeds 256 visits.',
             'MR_SIM_PLAYBACK')
        rows.append({'op':op,'from':now,'tick':dest,'rate':rate})
        now=dest
    for op in ops:
        need(type(op) is dict and type(op.get('op')) is str,'Invalid playback operation.')
        name=op['op']
        if name=='seek':
            need(op.keys()=={'op','tick'} and int_in(op['tick'],0,ticks-1),'Invalid seek.')
            visit(op['tick'],name)
        elif name=='step':
            need(op.keys()=={'op','ticks'} and type(op['ticks']) is int and op['ticks'] in (-1,1),
                 'Step advances or reverses by one tick.')
            visit(now+op['ticks'],name)
        elif name=='pause':
            need(op.keys()=={'op'},'Pause has no parameters.')
            visit(now,name)
        elif name=='play':
            need(op.keys()=={'op','count','stride','rate'} and int_in(op['count'],1,30) and
                 int_in(op['stride'],1,30) and op['rate'] in ('slow','normal','fast'),'Invalid playback rate.')
            for i in range(op['count']):
                stride=op['stride']*(2 if op['rate']=='fast' else 0 if op['rate']=='slow' and i%2==0 else 1)
                visit(now+stride,name,op['rate'])
        else:
            fail('MR_SIM_PLAYBACK','Unsupported playback operation.')
    return rows


def validate(plan):
    from mossrail_sim_devices import normalize
    from mossrail_sim_network import deliver
    need(type(plan) is dict and plan.keys()=={'schema','ticks','checkpoint','seed','network','players','playback'}
         and plan['schema']==SCHEMA and int_in(plan['ticks'],2,600)
         and int_in(plan['checkpoint'],1,plan['ticks']-1) and int_in(plan['seed'],0,2**32-1),
         'Expected a bounded v1 simulation plan.')
    ticks=plan['ticks']
    players=plan['players']
    need(type(players) is list and 1<=len(players)<=8 and len(players)*ticks<=MAX_WORK,
         'Expected one to eight replay lanes within the simulation budget.')
    visits=playback(plan['playback'],ticks)
    lanes={}
    for player in players:
        need(type(player) is dict and player.keys()=={'id','events'} and type(player['id']) is str and
             ID.fullmatch(player['id']) is not None and player['id'] not in lanes,'Invalid or duplicate player ID.')
        who=player['id']
        canonical=normalize(player['events'],ticks)
        controls,receipt=deliver(canonical,ticks,plan['seed'],who,plan['network'])
        lanes[who]={'canonical_events':canonical,'controls':controls,'network':receipt}
    return ticks,plan['checkpoint'],dict(sorted(lanes.items())),visits


def run(workspace,root,engine,plan,project):
    from mossrail_sim_native import run as native
    from mossrail_sim_summary import race
    raw,_=workspace.read(plan,256*1024)
    p=decode(raw)
    ticks,checkpoint,lanes,visits=validate(p)
    parts=address(project)
    trusted_project=Path(os.path.abspath(root)).joinpath(*parts)
    started=monotonic()
    with tempfile.TemporaryDirectory(prefix='mossrail-sim-') as folder:
        scratch=Path(folder)
        staged=scratch/'project'
        exe=scratch/'engine'
        try:
            pin=capsule.verified_stage(trusted_project,staged)
            engine_hash=capsule.stage_engine(Path(os.path.abspath(engine)),exe)
            for who,info in lanes.items():
                need(monotonic()-started<75,'Headless simulation exceeded the batch deadline.','MR_SIM_LIMIT')
                lane=scratch/('lane-'+who)
                lane.mkdir(mode=0o700)
                info['native']=native(exe,staged,info['controls'],ticks,checkpoint,lane)
        except Fault:
            raise
        except (capsule.Refused,kit.ProjectError,InventoryError,OSError,subprocess.SubprocessError):
            fail('MR_SIM_NATIVE','The sealed local project or native replay could not be verified.')
    native_lanes={i:v['native'] for i,v in lanes.items()}
    for visit in visits:
        tick=visit['tick']
        visit['snapshots']={}
        for name,result in native_lanes.items():
            frame=result['frames'][tick]
            visit['snapshots'][name]={'sha256':sha256(encode(frame)).hexdigest(),
                                      'events':frame.get('events',[]),'goal':frame.get('goal')}
    out={'schema':'mossrail.gameplay-sim-report/v1','ticks':ticks,'seed':p['seed'],
         'engine_sha256':engine_hash,'project':pin,'lanes':lanes,'race':race(native_lanes,ticks),
         'playback':visits,'model':'isolated-native-lanes-with-virtual-packet-transport'}
    need(len(encode(out))<=MAX_REPORT,'Simulation report exceeds 16 MiB.','MR_SIM_LIMIT')
    return out
