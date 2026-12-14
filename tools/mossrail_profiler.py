"""Profile a sealed native workload in an isolated staging directory."""
from hashlib import sha256
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

from asset_inventory import InventoryError
from mossrail_document import Fault, address, decode, encode, fail
import mossrail_project_kit as kit
import replay_capsule as capsule
from mossrail_profiler_process import launch
from mossrail_profiler_report import analyse

SCHEMA='mossrail.profiler-report/v1'
BOUNDS=16*1024*1024

def need(ok,message,code='MR_PROFILER_OPTIONS'):
    if not ok:
        fail(code,message)

def positive(value,lo,hi):
    return type(value) is int and lo<=value<=hi

def software_timer():
    env={'PATH':os.defpath,'EGL_PLATFORM':'surfaceless','LIBGL_ALWAYS_SOFTWARE':'1',
         'LP_NUM_THREADS':'2','MESA_SHADER_CACHE_DISABLE':'true','LANG':'C.UTF-8'}
    worker=Path(__file__).with_name('mossrail_profiler_gpu.py')
    try:
        r=subprocess.run(['/usr/bin/prlimit','--as=2147483648','--cpu=10','--',sys.executable,str(worker)],
                         stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,
                         env=env,timeout=12,check=False)
    except (OSError,subprocess.TimeoutExpired):
        fail('MR_PROFILE_GL_TIMER','Software OpenGL timer failed or exceeded deadline.')
    need(r.returncode==0 and len(r.stdout)<=16384,'Could not obtain OpenGL timer output.','MR_PROFILE_GL_TIMER')
    data=decode(r.stdout)
    if not data['ok']:
        d=data['diagnostic']
        raise Fault(d['code'],d['message'])
    return data['result']

def capture(workspace,root,engine,project,input,frames,mode,gpu,format,baseline,max_p95_ns,max_regression_ppm):
    need(positive(frames,1,600) and mode in ('headless','offscreen') and format in ('json','chrome','folded'),
         'Expected 1–600 frames and a supported capture mode and format.')
    need(max_p95_ns is None or positive(max_p95_ns,0,60_000_000_000),'Invalid frame p95 budget.')
    need(max_regression_ppm is None or positive(max_regression_ppm,0,10_000_000) and baseline is not None,
         'Relative budget requires a baseline and 0–10000000 ppm.')
    input_raw=workspace.read(input,192*1024)[0]
    old_doc=decode(workspace.read(baseline,BOUNDS)[0]) if baseline is not None else None
    previous=None
    run_mode=mode=='headless'
    parts=address(project)
    with tempfile.TemporaryDirectory(prefix='mossrail-profiler-') as folder:
        scratch=Path(folder); staged=scratch/'project';exe=scratch/'engine';path=scratch/'input.json';out=scratch/'out'
        try:
            full=capsule.input_doc(decode(input_raw),3600)
            ctl={'events':[row for row in full['events'] if row['frame']<frames]}
            project_pin=capsule.verified_stage(Path(os.path.abspath(root)).joinpath(*parts),staged)
            engine_sha=capsule.stage_engine(Path(os.path.abspath(engine)),exe)
            normalized=capsule.encode(ctl)
            path.write_bytes(normalized)
            workload={'project':project_pin,'input_sha256':sha256(normalized).hexdigest(),'frames':frames,'mode':mode,
                      'offscreen_capture':None if run_mode else frames,'os':platform.system(),
                      'arch':platform.machine(),'cpu_count':os.cpu_count()}
            if old_doc is not None:
                need(type(old_doc) is dict and old_doc.get('schema')==SCHEMA and old_doc.get('workload')==workload
                     and type(old_doc.get('profile')) is dict,'Baseline workload or schema differs.','MR_PROFILE_BASELINE')
                previous=old_doc['profile']
            command=[str(exe),'--project',str(staged),'--input',str(path),'--frames',str(frames),'--ecs','1',
                     '--headless','1' if run_mode else '0','--profile','1','--out',str(out)]
            if not run_mode:
                command+=['--scale','1','--capture',str(frames)]
            process=launch(command,scratch)
            native=decode(capsule.plain_file(out/'profile.json',BOUNDS))
            telemetry=capsule.plain_file(out/'telemetry.json',BOUNDS)
        except Fault:
            raise
        except (capsule.Refused,kit.ProjectError,InventoryError,OSError):
            fail('MR_PROFILER_NATIVE','Could not verify sealed local profiling inputs or output.')
    need(native.get('schema')=='mossrail.runtime-profile/v1' and native.get('dropped')==0,
         'Incomplete or invalid native profile.','MR_PROFILER_CAPTURE')
    profile=analyse(native['events'],frames,{'max_p95_ns':max_p95_ns,'max_regression_ppm':max_regression_ppm},previous)
    gpu_doc=software_timer() if gpu else None
    status=0 if profile['budget']['passed'] else 3
    if format=='chrome':
        return encode(profile['trace']),status
    if format=='folded':
        return profile['folded'].encode('utf-8'),status
    report=decode(telemetry)
    # The CPU rasterizer already records exact sprite overlap diagnostics.
    # This is a sum over sprite pairs, not whole-frame/GPU pixel overdraw.
    raster=None if run_mode else {
        'sprite_pair_overlap_pixels':sum(w['pixels'] for row in report['frames'] for w in row.get('warnings',[])
                                         if w.get('type')=='sprite_overlap'),
        'frames_with_sprite_overlap':sum(any(w.get('type')=='sprite_overlap' for w in row.get('warnings',[]))
                                         for row in report['frames'])}
    out={'schema':SCHEMA,'engine_sha256':engine_sha,'workload':workload,'project_nominal_fps':report['fps'],
         'software_raster':raster,
         'telemetry_sha256':sha256(telemetry).hexdigest(),'profile':profile,'process':process,'gpu':gpu_doc,
         'unavailable':{'display_fps':None,'hardware_gpu_ns':None,'vram_bytes':None,'input_to_display_ns':None,
                        'network_latency_ns':None,'gc_ns':None,'draw_calls':None,'triangles':None,'overdraw':None}}
    serialized=encode(out)
    need(len(serialized)<=BOUNDS,'Profiler report exceeds 16 MiB.','MR_PROFILER_CAPTURE')
    return serialized,status
