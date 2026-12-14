"""Compare actual native build profiles and enforce declared resource budgets."""
import argparse
from collections import Counter
import hashlib
import os
from pathlib import Path
import platform
import socket
import sys
import tempfile
from mossrail_document import Workspace, decode, encode, Fault, sha
from mossrail_profiler import software_timer
from mossrail_profiler_process import launch
from mossrail_optimize_stream import run as stream
from mossrail_optimize_quality import run as adaptive

ROOT=Path(__file__).resolve().parents[1]
ENGINE=ROOT/'build/engine'
BUDGETS={'cpu_p95_ns','cpu_p99_ns','ram_bytes','disk_output_bytes','stream_bytes_read','network_payload_bytes',
         'software_gl_ns','framebuffer_rgba_bytes','hardware_gpu_ns','hardware_vram_bytes'}
def need(v,msg):
    if not v:raise ValueError(msg)
def precise(x,lo,hi):return type(x) is int and lo<=x<=hi
def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def quant(ns):
    s=sorted(ns);need(s and all(x>=0 for x in s),'Empty or invalid timing sample.')
    return {f'p{k}_ns':s[(len(s)*k+99)//100-1] for k in (50,95,99)}
def hardware(cpu):
    info=Path('/proc/cpuinfo').read_text();model=next((x.split(':',1)[1].strip() for x in info.splitlines()
                 if x.startswith('model name') and ':' in x),'not exposed')
    mem=next((int(x.split()[1])*1024 for x in Path('/proc/meminfo').read_text().splitlines()
              if x.startswith('MemTotal:')),None)
    return {'cpu_model_as_exposed':model,'machine':platform.machine(),'kernel':platform.release(),
            'pinned_logical_cpu':cpu,'host_mem_bytes_as_exposed':mem,
            'gpu_device_visible':Path('/dev/dri').exists(),'shared_virtual_environment':True}
def run_one(engine,w,job,scale):
    with tempfile.TemporaryDirectory(prefix='studio-performance-') as folder:
        out=Path(folder)/'out'
        measured=launch([str(engine),'--project',str(w.path/job['project']),'--input',str(w.path/job['input']),
                         '--frames',str(job['frames']),'--scale',str(scale),'--capture','2',
                         '--profile','1','--out',str(out),*(['--screenshots','1'] if scale>1 else [])],Path(folder))
        ev=decode((out/'profile.json').read_bytes())
        telem=decode((out/'telemetry.json').read_bytes())
        spans=sorted((e['tick'],e['start_ns'],e['duration_ns']) for e in ev['events'] if e['phase']=='frame')
        need(ev['dropped']==0 and [i for i,_,_ in spans]==list(range(job['frames'])),'Invalid native frame timings.')
        warm=job['warmup'];d=[x[2] for x in spans[warm:]]
        starts=[a[1] for a in spans[warm:]]
        phases={}
        for name in sorted({e['phase'] for e in ev['events']}):
            t=[e['duration_ns'] for e in ev['events'] if e['phase']==name and e['tick']>=warm]
            if t:phases[name]=quant(t)
        claim={'scale':scale,'frame_count':len(spans),'measured_frames':len(d),'frame':quant(d),
               'frame_pacing':quant([b-a for a,b in zip(starts,starts[1:])]),
               'frame_budget_exceedances':sum(n>job['budget']['cpu_p95_ns'] for n in d),
               'profile_by_phase':phases,'process':measured,
               'disk_output_bytes':sum(f.stat().st_size for f in out.rglob('*') if f.is_file()),
               'simulation_sha256':sha(encode([{k:v for k,v in row.items() if k not in ('warnings',)} for row in telem['frames']])),
               'resolution':telem['resolution'],'screenshot_sha256':digest(out/'screenshot.png'),'stress_note':'PNG on every tick; 3x presentation export' if scale>1 else None}
        return claim,d,telem['frames']
def local_payload(raw):
    need(len(raw)<=4096,'Fixture control payload exceeds loopback witness budget.')
    left,right=socket.socketpair()
    with left,right:
        left.sendall(raw);left.shutdown(socket.SHUT_WR);parts=[]
        while (data:=right.recv(4096)):parts.append(data)
    received=b''.join(parts);need(received==raw,'Local stream bytes changed.')
    return {'transport':'AF_UNIX socketpair (local payload only)','payload_bytes':len(received),'sha256':sha(received)}
def budget_rows(budget,samples):
    rows=[]
    for k,v in sorted(budget.items()):
        rows.append({'metric':k,'value':samples[k],'budget':v,
                     'status':('not_required' if v is None else 'unmeasured' if samples[k] is None
                               else 'pass' if samples[k]<=v else 'fail')})
    return rows
def run(w,job,reference):
    need(type(job) is dict and set(job)=={'project','input','frames','warmup','stress_scale','budget','max_relative_p95_ppm','stream'}
         and precise(job['frames'],130,360) and precise(job['warmup'],0,30)
         and precise(job['stress_scale'],2,3) and precise(job['max_relative_p95_ppm'],0,10_000_000),'Invalid performance job.')
    budget=job['budget']
    need(type(budget) is dict and set(budget)==BUDGETS
         and all(v is None or precise(v,1,10**12) for v in budget.values())
         and budget['cpu_p95_ns'] is not None,'Bad budget coverage.')
    _,_=w.read(job['project'],2*1024*1024)
    raw=w.read(job['input'],4096)[0]
    aff=os.sched_getaffinity(0);cpu=min(aff);os.sched_setaffinity(0,{cpu})
    try:
        r,_,_=run_one(reference,w,job,1);c,t,frames=run_one(ENGINE,w,job,1)
        stress,stress_ticks,stressed=run_one(ENGINE,w,job,job['stress_scale'])
    finally:os.sched_setaffinity(0,aff)
    gpu=software_timer();st=stream(w,job['stream']);lp=local_payload(raw)
    # Run the real quality controller on measured timings in sequential epochs.
    # Its changes are a replayed schedule; the separate renders prove profiles.
    dims=c['resolution'];n=min(64,len(t),len(stress_ticks))
    quality=adaptive(w,{'width':dims[0]*job['stress_scale'],'height':dims[1]*job['stress_scale'],
         'target_us':max(1,budget['cpu_p95_ns']//1000),'downgrade_after':2,'upgrade_after':6,
         'headroom_ppm':700000,'minimum':'native','initial':'high',
         'presets':[{'id':'native','scale_ppm':(1_000_000+job['stress_scale']-1)//job['stress_scale'],
                     'particle_limit':32,'ui_interval':2},
                    {'id':'high','scale_ppm':1000000,'particle_limit':128,'ui_interval':1}],
         'frames':[{'frame_us':ns//1000,'particles':f.get('particles',0),'ui_dirty':bool(f.get('events'))}
                    for ns,f in [*zip(stress_ticks[:n],stressed[job['warmup']:]),*zip(t[:n],frames[job['warmup']:])]]})
    hw=hardware(cpu)
    samples={'cpu_p95_ns':c['frame']['p95_ns'],'cpu_p99_ns':c['frame']['p99_ns'],
             'ram_bytes':c['process']['max_rss_bytes'],'disk_output_bytes':c['disk_output_bytes'],
             'stream_bytes_read':st['optimized']['bytes_read'],'network_payload_bytes':lp['payload_bytes'],
             'software_gl_ns':quant(gpu['elapsed_ns'])['p95_ns'],'framebuffer_rgba_bytes':4*dims[0]*dims[1],
             'hardware_gpu_ns':None,'hardware_vram_bytes':None}
    rows=budget_rows(budget,samples)
    p95=r['frame']['p95_ns'];rel=(c['frame']['p95_ns']-p95)*1_000_000//max(1,p95)
    equivalent=r['simulation_sha256']==c['simulation_sha256']==stress['simulation_sha256']
    return {'schema':'mossrail.studio-perf/v1','pass':equivalent and rel<=job['max_relative_p95_ppm']
            and all(q['status'] in ('pass','not_required') for q in rows),
            'hardware':hw,'reference_build_sha256':digest(reference),'candidate_build_sha256':digest(ENGINE),
            'reference':r,'candidate':c,'stress':stress,'same_simulation':equivalent,
            'same_native_screenshot':r['screenshot_sha256']==c['screenshot_sha256'],'p95_change_ppm':rel,
            'p95_max_relative_change_ppm':job['max_relative_p95_ppm'],'budgets':rows,'software_gl':gpu,
            'streaming':st,'network_payload':lp,
            'adaptive':{k:quality[k] for k in ('transitions','totals','saved','scope')},
            'limits':'Native CPU wall times, software EGL timer, file/payload byte counts. No physical GPU, VRAM or network device measurement.'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',required=True)
    p.add_argument('--reference-engine',type=Path,required=True);p.add_argument('--reference-sha256',required=True);a=p.parse_args()
    try:
        ref=a.reference_engine.absolute()
        need(ref.is_file() and ref.resolve()==ref and digest(ref)==a.reference_sha256,'Reference executable must match its pinned build.')
        current=digest(ENGINE);need(current!=a.reference_sha256,'Expected two distinct builds.')
        with Workspace(ROOT,ENGINE,read_only=True) as w:r=run(w,decode(w.read(a.job,192*1024)[0]),ref)
        need(current==digest(ENGINE) and a.reference_sha256==digest(ref),'Build changed during profiling.')
        sys.stdout.buffer.write(encode(r));return 0 if r['pass'] else 3
    except (ValueError,Fault,KeyError,TypeError,OSError) as e:
        p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
