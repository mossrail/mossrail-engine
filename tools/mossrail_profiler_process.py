"""Measure a trusted Linux-native child using wait4 and bounded /proc sampling."""
import os
from pathlib import Path
import signal
import subprocess
from time import monotonic_ns,sleep
from mossrail_document import Fault

PERIOD=5_000_000
MAX_SAMPLES=6000

def observe(pid):
    try:
        with open(f'/proc/{pid}/status','rb') as f:
            data=f.read(65536)
    except OSError:
        return None,None
    rss=threads=None
    for line in data.splitlines():
        z=line.split()
        if len(z)==3 and z[0]==b'VmRSS:' and z[1].isdigit() and z[2]==b'kB':
            rss=int(z[1])*1024
        elif len(z)==2 and z[0]==b'Threads:' and z[1].isdigit():
            threads=int(z[1])
    return (rss,threads) if rss is not None else (None,None)

def launch(command,cwd,*,timeout=20):
    if type(timeout) not in (int,float) or not 0<timeout<=30 or not isinstance(command,(list,tuple)) or not (
        1<=len(command)<=64 and Path(command[0]).is_absolute()):
        raise Fault('MR_PROFILE_PROCESS','Expected a bounded trusted native command.')
    child=None;reaped=False
    start=monotonic_ns();deadline=start+int(timeout*1e9)
    samples=0;rss_max=threads_max=None
    try:
        child=subprocess.Popen(['/usr/bin/prlimit','--fsize=16777216','--',*map(str,command)],
                               cwd=cwd,env={'PATH':os.defpath,'LC_ALL':'C'},start_new_session=True,
                               stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        while True:
            waited,status,usage=os.wait4(child.pid,os.WNOHANG)
            if waited:
                reaped=True
                child.returncode=os.waitstatus_to_exitcode(status)
                break
            now=monotonic_ns()
            if now>=deadline:
                raise Fault('MR_PROFILE_TIMEOUT','Native profiling exceeded its deadline.')
            if samples<MAX_SAMPLES:
                rss,threads=observe(child.pid)
                if rss is not None:
                    samples+=1;rss_max=max(rss,rss_max or 0)
                if threads is not None:
                    threads_max=max(threads,threads_max or 0)
            sleep(min(PERIOD,deadline-now)/1_000_000_000)
        if child.returncode!=0:
            raise Fault('MR_PROFILE_PROCESS','Native profiling returned a failure.')
        return {'wall_ns':monotonic_ns()-start,'cpu_user_ns':round(usage.ru_utime*1e9),
                'cpu_system_ns':round(usage.ru_stime*1e9),'max_rss_bytes':usage.ru_maxrss*1024,
                'observed_rss_max_bytes':rss_max,'observed_threads_max':threads_max,
                'samples':samples,'sample_period_ms':5,'hardware_counters':None,
                'allocation_counters':None,'network_counters':None}
    except OSError:
        raise Fault('MR_PROFILE_PROCESS','Could not monitor the trusted child.') from None
    finally:
        if child is not None and not reaped:
            try:
                os.killpg(child.pid,signal.SIGKILL)
            except ProcessLookupError:
                pass
            _,status,_=os.wait4(child.pid,0)
            child.returncode=os.waitstatus_to_exitcode(status)
