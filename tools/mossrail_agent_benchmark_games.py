"""One fixed local Mossrail genre baseline, with scoped evidence per case."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from mossrail_document import Fault, Workspace
from replay_capsule import Refused, plain_file
from scene_dependencies import strict_json

SCHEMA='mossrail.agent-benchmark-games/v1'
SEED=73
TICKS=120
CAP=8*1024*1024
HEX=re.compile(r'[a-f0-9]{64}\Z')


def need(ok,msg):
    if not ok:
        raise Fault('MR_AGENT_BENCHMARK_LOCAL',msg)


def digest(value):
    return sha256(value).hexdigest()


def canon(value):
    return json.dumps(value,ensure_ascii=True,allow_nan=False,sort_keys=True,separators=(',',':')).encode('ascii')


def _command(command,work):
    with tempfile.TemporaryFile(dir=work) as out:
        p=subprocess.run(['/usr/bin/prlimit','--fsize=33554432','--cpu=15','--core=0','--',*map(str,command)],
                         cwd=work,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.DEVNULL,
                         env={'PATH':os.defpath,'LC_ALL':'C','HOME':str(work),'TMPDIR':str(work),
                              'PYTHONDONTWRITEBYTECODE':'1'},timeout=22,check=False)
        need(p.returncode==0,'A fixed native or genre CLI baseline failed.')
        out.seek(0)
        raw=out.read(CAP+1)
        need(len(raw)<=CAP,'The fixed baseline exceeded its output cap.')
        return raw


def _platform(root,engine,work):
    with Workspace(root,engine,read_only=True) as repo:
        original=repo.read('tests/fixtures/platformer-input.json',64*1024)[0]
    scripts={'idle':canon({'events':[]}), 'fixed':original}
    project=work/'platformer'
    _command([engine,'--new',project,'--template','platformer'],work)
    for name,b in scripts.items():
        (work/(name+'.json')).write_bytes(b)
    observed={}
    for label,source in (('idle','idle'),('fixed','fixed'),('repeat','fixed')):
        out=work/label
        _command([engine,'--project',project,'--input',work/(source+'.json'),'--frames',TICKS,
                  '--headless','1','--ecs','1','--out',out],work)
        telemetry=plain_file(out/'telemetry.json',CAP)
        ecs=plain_file(out/'world.ecs.json',CAP)
        report=strict_json(telemetry)
        frames=report['frames']
        need(report['frame_count']==TICKS and len(frames)==TICKS and
             all(r['frame']==i and type(r['goal']) is bool for i,r in enumerate(frames)),
             'Platformer replay did not produce the exact native frame range.')
        reached=next((row['frame'] for row in frames if row['goal']),None)
        observed[label]=(telemetry,ecs,reached)
    bad,good,again=(observed[k] for k in ('idle','fixed','repeat'))
    need(bad[2] is None and good[2] is not None and good==again,
         'The correction failed its before/after goal or native byte-replay oracle.')
    return (
        {'id':'platformer','status':'passed','scope':'Native built-in starter; authored input, headless ECS.',
         'frames':TICKS,'goal_frame':good[2],'telemetry_sha256':digest(good[0]),'ecs_sha256':digest(good[1])},
        {'id':'correction-replay','status':'passed','scope':'Fixed test input repair, not autonomous agent debugging.',
         'before':{'goal_frame':bad[2],'telemetry_sha256':digest(bad[0]),'input_sha256':digest(scripts['idle'])},
         'after':{'goal_frame':good[2],'telemetry_sha256':digest(good[0]),'input_sha256':digest(original)},
         'repeat_telemetry_equal':good[0]==again[0],'repeat_ecs_equal':good[1]==again[1]})


def _genres(root,engine,work):
    genres={}
    for name in ('metroidvania','action-rpg','fps','arena','open-world','rts'):
        c=_command([root/'mossrail','--workspace',work,'--engine',engine,'genres','demo',name,'--seed',SEED],work)
        data=strict_json(c)
        need(data.get('schema')=='mossrail.genre/v1' and data.get('template')==name and
             data.get('status')=='won' and type(data.get('trace')) is list and data['trace'],
             'Starter did not reach its required objective.')
        genres[name]=data

    def case(name,check,desc,id=None,**facts):
        b=genres[name]
        need(check,'A starter failed its genre-specific evidence oracle.')
        return {'id':id or name,'status':'passed','scope':desc,'starter':name,'seed':SEED,
                'steps':len(b['trace']),'rules_state_sha256':digest(canon(b['state'])),**facts}

    def space(name):
        s=genres[name]['space3d']
        steps=s['steps']
        need(s['engine']=='Space3D' and len(steps)==len(genres[name]['trace'])
             and all(type(r['frame_sha256']) is str and HEX.fullmatch(r['frame_sha256']) for r in steps)
             and all(a['tick']<b['tick'] for a,b in zip(steps,steps[1:])),
             'Spatial starter lacks ordered native Space3D frame evidence.')
        return {'native_frames':len(steps),'last_native_frame_sha256':steps[-1]['frame_sha256'],
                'scene_sha256':s['scene_sha256'],'last_native_tick':steps[-1]['tick']}

    s=genres['metroidvania']['state']
    met=case('metroidvania',set(s['abilities'])=={'dash','jump'} and all(s['gates'].values()),
             'Bounded room/ability gate rules, not a full metroidvania level.',
             abilities=s['abilities'],gates=s['gates'])
    s=genres['action-rpg']['state']
    rpg=case('action-rpg',s['relic']=='equipped' and s['guardian']==0,
             'RPG rules synchronized with an existing Space3D action replay; not a complete 3D RPG.',
             id='rpg-3d',guardian_defeated=True,relic_equipped=True,**space('action-rpg'))
    s=genres['fps']['state']
    peers=genres['arena']['transport']
    fps=case('fps',s['orb']==0 and peers.get('kind')=='AF_UNIX socketpair' and peers.get('peers')==2 and
             {row['actor'] for row in peers['accepted']}=={1,2},
             'FPS starter and a separate two-peer local arena. Not a networked FPS or public server.',
             id='fps-plus-local-multiplayer',fps_objective=True,local_match_only=True,
             fps_networked=False,local_arena_actions=len(peers['accepted']),
             local_arena_state_sha256=digest(canon(genres['arena']['state'])),**space('fps'))
    s=genres['open-world']['state']
    world=case('open-world',len(s['journal'])>=3 and len(s['active_chunks'])<=2 and len(s['seen_chunks'])>=3 and
               s['pos']==[0,0] and all(r['terrain_sha256']==s['seen_chunks'][k] for k,r in s['journal'].items()),
               'Three surveyed procedural chunks, two resident and a native spatial preview; not a whole world.',
               surveyed=len(s['journal']),resident=len(s['active_chunks']),returned_to_origin=True,
               terrain_pins=s['seen_chunks'],**space('open-world'))
    s=genres['rts']['state']
    rts=case('rts',s['enemy']==0 and s['base_hp']>0,
             'Deterministic strategy starter with resource income, orders and objective, not a full strategy game.',
             id='strategy',objective='captured-post',economy={'remaining_ore':s['ore'],'surviving_army':s['army']})
    return [met,rpg,fps,world,rts]


def run(root:Path,engine:Path,temp:Path):
    """Mossrail-only fixed starter observations, not a cross-engine agent ranking."""
    try:
        root=Path(root).resolve(strict=True); engine=Path(engine).resolve(strict=True)
        engine_id=digest(plain_file(engine,64*1024*1024))
        with tempfile.TemporaryDirectory(prefix='mossrail-genre-benchmark-',dir=Path(temp)) as name:
            work=Path(name)
            platform,repair=_platform(root,engine,work)
            cases=[platform,*_genres(root,engine,work),repair]
        return {'schema':SCHEMA,'engine':'mossrail','engine_sha256':engine_id,'passed':True,'cases':cases,
                'evidence_sha256':digest(canon(cases)),
                'scope':{'runtime_baselines_only':True,'complete_games':False,'model_driven_generation_tested':False,
                         'external_network_used':False,'external_engines_run':False,'human_quality_claim':False,
                         'hardware_performance_claim':False,'tokens_measured':None}}
    except (OSError,Refused,ValueError,TypeError,AttributeError,KeyError,RecursionError,subprocess.SubprocessError) as exc:
        raise Fault('MR_AGENT_BENCHMARK_LOCAL','Could not complete the fixed local benchmark scenario.') from exc
