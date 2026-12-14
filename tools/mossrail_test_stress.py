"""One bounded, profiled headless gameplay stress case for the native test framework."""
import hashlib
import json
from pathlib import Path
import tempfile

from mossrail_document import Fault, Workspace, address
from mossrail_profiler_process import launch
from mossrail_profiler_report import analyse
from scene_dependencies import strict_json
from replay_capsule import Refused, plain_file

SCHEMA='mossrail.test-stress/v1'
FRAMES=240
EXTRA=48
READ_CAP=8*1024*1024
DEMO='demos/portable/ronda-neon/'
BUDGETS={'wall_ns':20_000_000_000,'max_rss_bytes':256*1024*1024,
         'load_project_ns':5_000_000_000,'frame_p95_ns':100_000_000,'receipt_bytes_each':READ_CAP}


def need(ok,msg):
    if not ok:
        raise Fault('MR_TEST_STRESS',msg)


def encode(doc):
    return json.dumps(doc,ensure_ascii=True,allow_nan=False,sort_keys=True,separators=(',',':')).encode('ascii')


def _fixture(root,engine,folder):
    with Workspace(root,engine,read_only=True) as source:
        read=lambda p,cap=512*1024:source.read(DEMO+p,cap)[0]
        project=strict_json(read('project.json'))
        related=set(project['sprites'].values())|set(project['sfx'].values())|set(project['music']['tracks'])
        need(len(related)<=32,'Stress fixture asset inventory exceeds its bounds.')
        for path in sorted(related):
            parts=address(path)
            dest=folder.joinpath(*parts)
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(read(path))
        drive=strict_json(read('input.json'))
    terrain=project['map']
    occupied={tuple(a['at']) for a in [project['player'],*project['actors']]}
    points=[(x*16+8,y*16+8) for y,row in enumerate(terrain) for x,material in enumerate(row)
            if material=='0' and (x*16+8,y*16+8) not in occupied][:EXTRA]
    need(len(points)==EXTRA,'Stress fixture lacks enough valid open tiles.')
    for i,(x,y) in enumerate(points):
        project['actors'].append({'id':f'load-actor-{i:02d}','sprite':'keeper','at':[x,y]})
    colliders=[{'id':f'load-shape-{i:02d}','collider2d':{'box':[x+4,y+3,2,2],'layer':4,'mask':1}}
               for i,(x,y) in enumerate(points)]
    project['collision_scene']='colliders.json'
    (folder/'colliders.json').write_bytes(encode({'version':1,'nodes':colliders}))
    project_raw=encode(project)
    (folder/'project.json').write_bytes(project_raw)
    drive['events']=[row for row in drive['events'] if row['frame']<200]
    drive['events'] += [{'frame':200,'keys':['left']},{'frame':215,'keys':['up']},{'frame':230,'keys':[]}]
    (folder/'input.json').write_bytes(encode(drive))
    return len(project['actors']),hashlib.sha256(project_raw).hexdigest()


def run(root:Path,engine:Path,temp:Path):
    """Return actual process observations and budget outcomes, not FPS claims."""
    try:
        engine=Path(engine).resolve(strict=True)
        with tempfile.TemporaryDirectory(prefix='mossrail-test-stress-',dir=Path(temp)) as raw:
            work=Path(raw); project=work/'fixture';out=work/'native'
            project.mkdir(mode=0o700)
            actors,fixture_sha=_fixture(root,engine,project)
            process=launch([engine,'--project',project/'project.json','--input',project/'input.json',
                            '--frames',str(FRAMES),'--profile','1','--ecs','1','--headless','1','--out',out],
                           work,timeout=20)
            files={name:plain_file(out/name,READ_CAP) for name in ('world.ecs.json','telemetry.json','profile.json')}
        ecs,telemetry,profile=[strict_json(files[name]) for name in ('world.ecs.json','telemetry.json','profile.json')]
        traces=telemetry.get('frames')
        need(telemetry.get('frame_count')==FRAMES and type(traces) is list and len(traces)==FRAMES and
             all(type(row) is dict and row.get('frame')==tick for tick,row in enumerate(traces)),
             'Stress replay did not emit all native frames.')
        # Confirm additions made it through parser and runtime, not just scene authoring.
        types=ecs['types']
        loaded=types['StaticCollider2D']['rows']
        entities=types['RuntimeEntity']['rows']
        actual_actors=sum(1 for _,row in entities if row.get('id','').startswith('load-actor-'))
        need(len(loaded)==EXTRA and actual_actors==EXTRA,'Stress fixture did not materialize in native ECS.')
        need(profile.get('schema')=='mossrail.runtime-profile/v1' and profile.get('dropped')==0 and
             type(profile.get('events')) is list,'Stress profile is incomplete.')
        loading=[e['duration_ns'] for e in profile['events'] if e.get('phase')=='load_project' and e.get('tick')==-1]
        need(len(loading)==1 and type(loading[0]) is int and loading[0]>0,
             'Stress run did not measure project loading.')
        timings=analyse(profile['events'],FRAMES)['frames']
        observed={'wall_ns':process['wall_ns'],'max_rss_bytes':process['max_rss_bytes'],
                  'load_project_ns':loading[0],'frame_p95_ns':timings['p95_ns'],
                  'receipt_bytes_each':max(map(len,files.values()))}
        checks={key:0<observed[key]<=limit for key,limit in BUDGETS.items()}
        return {'schema':SCHEMA,'mode':'headless-native','frames':FRAMES,'project_json_sha256':fixture_sha,
                'workload':{'authored_npcs':actors,'stress_actors_observed':actual_actors,
                            'stress_colliders_observed':len(loaded),'native_frame_sequence_verified':True},
                'observed':observed,'profile_frames':timings,'process':process,'budgets':dict(BUDGETS),'checks':checks,
                'passed':all(checks.values()),
                'receipts':{name:{'bytes':len(blob),'sha256':hashlib.sha256(blob).hexdigest()} for name,blob in files.items()},
                'limits':{'child_file_ceiling_bytes':16*1024*1024,'peak_rss_is_process_not_heap':True,
                          'fps_hardware_claim':False,'sampled_peaks_may_be_missed':True}}
    except (OSError,KeyError,ValueError,TypeError,AttributeError,RecursionError,Refused) as exc:
        raise Fault('MR_TEST_STRESS','Could not measure the bounded native stress fixture.') from exc
