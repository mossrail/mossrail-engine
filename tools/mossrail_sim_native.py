"""Bounded native baseline and checkpoint restore with trace/ECS parity."""
import os
from pathlib import Path
import subprocess
from time import monotonic

from asset_inventory import InventoryError, project_root
from mossrail_document import Fault, decode, fail
import mossrail_project_kit as kit
import replay_capsule as capsule
from replay_compare import MAX_BYTES

MAX_STATE=8*1024*1024
KEYS=('left','right','up','down','jump','interact')

def need(ok,code,message):
    if not ok:
        fail(code,message)

def snapshot(path):
    with project_root(path) as root:
        return kit.lock_payload(root,kit.read_bytes(root,kit.MANIFEST,16*1024))

def split_input(events,start):
    held=[]
    for row in events:
        if row['frame']>start:
            break
        held=row['keys']
    return {'events':[{'frame':0,'keys':held}]+[
        {'frame':row['frame']-start,'keys':row['keys']} for row in events if row['frame']>start]}

def segment(engine,project,work,controls,start,count,saves,deadline):
    work.mkdir(mode=0o700)
    script=work/'input.json'
    script.write_bytes(capsule.encode(controls))
    output=work/'native'
    cmd=['/usr/bin/prlimit','--fsize='+str(MAX_BYTES),'--',str(engine),
         '--project',str(project),'--headless','1','--ecs','1','--frames',str(count),
         '--input',str(script),'--out',str(output)]
    if saves is not None:
        cmd+=['--save-root',str(saves),'--save-slot','simulation']
        if start:
            cmd+=['--resume','1']
    remaining=deadline-monotonic()
    need(remaining>0,'MR_SIM_TIMEOUT','Native simulation deadline expired.')
    result=subprocess.run(cmd,cwd=work,env={'PATH':os.defpath,'LC_ALL':'C'},
                          stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                          timeout=remaining,check=False)
    need(result.returncode==0,'MR_SIM_RUNTIME','Native simulation did not complete.')
    doc=decode(capsule.plain_file(output/'telemetry.json',MAX_BYTES))
    frames=doc.get('frames') if type(doc) is dict else None
    need(type(frames) is list and len(frames)==count and doc.get('version')==1 and
         doc.get('frame_count')==count and type(doc.get('seed')) is int and type(doc.get('fps')) is int and
         type(doc.get('resolution')) is list and len(doc['resolution'])==2,'MR_SIM_TELEMETRY','Unexpected native header.')
    need(all(type(row) is dict and type(row.get('frame')) is int and row['frame']==index and
         type(row.get('goal')) is bool and all(type(row.get(k)) is list for k in ('entities','collisions','warnings','events'))
         for index,row in enumerate(frames,start)),'MR_SIM_TELEMETRY','Native frames must be complete and consecutive.')
    if saves is not None:
        need(doc.get('start_frame')==start and doc.get('restored_from')==('primary' if start else 'new'),
             'MR_SIM_CHECKPOINT','Unexpected native checkpoint origin.')
    return doc,capsule.plain_file(output/'world.ecs.json',MAX_STATE)

def run(engine,project,controls,ticks,checkpoint,scratch):
    """Checkpoint split denotes completed ticks, not the last frame index."""
    need(type(ticks) is int and 1<=ticks<=600 and type(checkpoint) is int and 0<checkpoint<ticks,
         'MR_SIM_INPUT','Ticks and split must be in range.')
    try:
        controls=capsule.input_doc(controls,ticks)
        engine,project,scratch=(Path(p).resolve(strict=True) for p in (engine,project,scratch))
        need(project not in (scratch,*scratch.parents) and scratch not in (project,*project.parents),
             'MR_SIM_IO','Project and scratch must occupy separate directories.')
        prior=snapshot(project)
        deadline=monotonic()+35
        whole,ecs=segment(engine,project,scratch/'baseline',controls,0,ticks,None,deadline)
        saves=scratch/'saves'
        saves.mkdir(mode=0o700)
        events=controls['events']
        first_input={'events':[row for row in events if row['frame']<checkpoint]}
        first,_=segment(engine,project,scratch/'before',first_input,0,checkpoint,saves,deadline)
        receipt=decode(capsule.plain_file(saves/'simulation.save.json',MAX_STATE))
        state=receipt['payload']['state']
        next_frame=state.get('next_frame')
        held=first_input['events'][-1]['keys'] if first_input['events'] else []
        mask=sum(1<<i for i,k in enumerate(KEYS) if k in held)
        need(next_frame==checkpoint and state.get('control',{}).get('input')==mask,'MR_SIM_CHECKPOINT',
             'Checkpoint tick or retained input does not match the first segment.')
        second,resumed=segment(engine,project,scratch/'after',split_input(events,checkpoint),
                               checkpoint,ticks-checkpoint,saves,deadline)
        meta=('version','seed','fps','resolution')
        need(all(whole[k]==first[k]==second[k] for k in meta),'MR_SIM_DIVERGENCE','Native run metadata diverged.')
        frames=whole['frames']
        for i,row in enumerate(first['frames']+second['frames']):
            need(capsule.encode(row)==capsule.encode(frames[i]),'MR_SIM_DIVERGENCE',
                 f'Checkpoint telemetry first differs at frame {i}.')
        need(ecs==resumed,'MR_SIM_DIVERGENCE','Final checkpoint ECS bytes diverged.')
        need(snapshot(project)==prior,'MR_SIM_PROJECT','Stage content changed during simulation.')
        return {'frames':frames,'ecs_sha256':capsule.digest(ecs),'telemetry_sha256':capsule.digest(capsule.encode(frames)),
                'seed':whole['seed'],'fps':whole['fps'],'resolution':whole['resolution'],
                'checkpoint':{'split_tick':checkpoint,'next_frame':next_frame,'resumed_from':second['restored_from'],
                              'frames_equal':True,'ecs_equal':True,'held_mask':mask}}
    except subprocess.TimeoutExpired:
        raise Fault('MR_SIM_TIMEOUT','Native simulation deadline expired.') from None
    except (kit.ProjectError,InventoryError):
        raise Fault('MR_SIM_PROJECT','Could not verify the staged project.') from None
    except capsule.Refused as exc:
        raise Fault('MR_SIM_INPUT',str(exc)) from None
    except Fault:
        raise
    except (OSError,KeyError,ValueError,TypeError,AttributeError,RecursionError):
        raise Fault('MR_SIM_IO','Could not read native simulation inputs or receipts.') from None
