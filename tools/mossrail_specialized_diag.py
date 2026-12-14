"""Local specialized physics, virtual network, runtime and memory diagnostics."""
from pathlib import Path
import tempfile

from mossrail_document import Fault
from scene_dependencies import strict_json
import replay_capsule as capsule


def network(root, plan, latency, jitter, loss_ppm):
    from mossrail_sim_gameplay import validate
    raw, _ = root.read(plan, 256*1024)
    try:
        doc = strict_json(raw)
    except (ValueError,RecursionError) as exc:
        raise Fault('MR_SPECIALIZED_NETWORK','Simulation plan must be strict UTF-8 JSON.') from exc
    if type(doc) is not dict or 'network' not in doc:
        raise Fault('MR_SPECIALIZED_NETWORK', 'Expected a typed local gameplay simulation plan.')
    doc['network'] = {'latency':latency, 'jitter':jitter, 'loss_ppm':loss_ppm}
    ticks, _, lanes, _ = validate(doc)
    return {'schema':'mossrail.specialized-network/v1','kind':'virtual-packet-delivery',
            'real_network':False,'time_unit':'game_ticks','ticks':ticks,'settings':doc['network'],
            'lanes':{key:lane['network'] for key,lane in lanes.items()}}


def _profile(root, frames, mode):
    from mossrail_profiler_process import launch
    from mossrail_profiler_report import analyse
    with tempfile.TemporaryDirectory(prefix='mossrail-specialized-diag-') as folder:
        work = Path(folder)
        engine = Path(root.engine).absolute()
        project, output = work/'game', work/'out'
        launch([engine,'--new',project,'--template','topdown-rpg'],work,timeout=10)
        command = [engine,'--project',project/'project.json','--input',project/'input.json',
                   '--frames',str(frames),'--out',output,'--profile','1','--ecs','1',
                   '--headless','1' if mode=='headless' else '0']
        if mode=='offscreen':
            command.extend(['--scale','1','--capture','1'])
        process = launch(command,work,timeout=20)
        try:
            native = strict_json(capsule.plain_file(output/'profile.json',16*1024*1024))
        except (capsule.Refused,OSError,ValueError) as exc:
            raise Fault('MR_SPECIALIZED_PROFILE','Native profiling receipt missing or unreadable.') from exc
        if (type(native) is not dict or native.get('schema') != 'mossrail.runtime-profile/v1'
                or native.get('dropped')!=0 or type(native.get('events')) is not list):
            raise Fault('MR_SPECIALIZED_PROFILE','Native profiling evidence is not complete.')
        profile = analyse(native['events'],frames)
    return {'template':'topdown-rpg','mode':mode,'frames':frames},process,profile


def runtime(root, frames):
    workload,process,profile = _profile(root,frames,'headless')
    return {'schema':'mossrail.specialized-runtime/v1','workload':workload,
            'frame_times':profile['frames'],'phases':profile['phases'],
            'process':{key:process[key] for key in ('wall_ns','cpu_user_ns','cpu_system_ns')},
            'display_fps':None,'hardware_gpu_ns':None}


def memory(root, frames):
    workload,process,_ = _profile(root,frames,'offscreen')
    return {'schema':'mossrail.specialized-memory/v1','workload':workload,
            'process':{k:process[k] for k in ('max_rss_bytes','observed_rss_max_bytes','observed_threads_max',
                      'samples','sample_period_ms','allocation_counters')},
            'vram_bytes':None,'sampled_peaks_may_be_missed':True}


_FRAMES = {'min':1,'max':180}
TOOLS = {
    'physics-debugger': {
        'title':'Physics Debugger: colisores, áreas e raios nativos',
        'argv':['physics-query','{scene}'],'backend':'engine',
        'sample':{'scene':'fixtures/physics-query/sensors.json'},
    },
    'network-debugger': {
        'title':'Network Debugger: latência e perda virtuais, sem sockets',
        'handler':network,'schema':'mossrail.specialized-network/v1',
        'sample':{'plan':'fixtures/sim-gameplay/ronda.json','latency':4,'jitter':2,'loss_ppm':250000},
        'types':{'latency':{'min':0,'max':60},'jitter':{'min':0,'max':30},'loss_ppm':{'min':0,'max':1000000}},
    },
    'profiler': {
        'title':'Profiler: tempos medidos no fluxo nativo headless',
        'handler':runtime,'schema':'mossrail.specialized-runtime/v1',
        'sample':{'frames':120},'types':{'frames':_FRAMES},
    },
    'memory-profiler': {
        'title':'Memory Profiler: RSS do processo e amostras de threads (Linux)',
        'handler':memory,'schema':'mossrail.specialized-memory/v1',
        'sample':{'frames':120},'types':{'frames':_FRAMES},
    },
}
