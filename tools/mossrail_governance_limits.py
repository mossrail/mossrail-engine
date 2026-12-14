"""Linux OS limits on a fixed, local read-only governance probe."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
from time import monotonic_ns, sleep

from mossrail_document import Fault
from scene_dependencies import strict_json

LIMITS = {
    'cpu_seconds':(1,5), 'address_space_mib':(64,512), 'open_files':(16,128),
    'file_bytes':(4096,1048576), 'deadline_ms':(100,10000),
}
# Static trusted launch glue; no source, flags, environment or path from the job.
_WORKER = """import json, os, resource, sys
names={'cpu_seconds':resource.RLIMIT_CPU,'address_space_bytes':resource.RLIMIT_AS,
       'open_files':resource.RLIMIT_NOFILE,'file_bytes':resource.RLIMIT_FSIZE,
       'core_bytes':resource.RLIMIT_CORE}
limits={key:list(resource.getrlimit(value)) for key,value in names.items()}
os.write(1,(json.dumps(limits,separators=(',',':'))+'\\n').encode('ascii'))
os.execve(sys.argv[1],[sys.argv[1],'physics-query',sys.argv[2]],os.environ)
"""


def need(ok, message, code='MR_GOVERNANCE_LIMITS', **extra):
    if not ok:
        raise Fault(code, message, **extra)


def integer(v, lo, hi):
    return type(v) is int and lo <= v <= hi


def validate(spec):
    need(type(spec) is dict and set(spec)=={'operation','samples','limits'}
         and spec['operation']=='physics-query' and integer(spec['samples'],1,128),
         'Expected the fixed physics-query operation and 1–128 observations.')
    lim = spec['limits']
    need(type(lim) is dict and lim.keys()==LIMITS.keys()
         and all(integer(lim[k],*bounds) for k,bounds in LIMITS.items()),
         'Invalid host process ceilings.')
    return dict(lim)


def wait(command, cwd, stdout, deadline_ms):
    started = monotonic_ns()
    end = started + deadline_ms*1_000_000
    job = subprocess.Popen(command, cwd=cwd, start_new_session=True,
                           env={'PATH':os.defpath,'LC_ALL':'C','PYTHONDONTWRITEBYTECODE':'1'},
                           stdin=subprocess.DEVNULL, stdout=stdout, stderr=subprocess.DEVNULL)
    reaped=False
    try:
        while True:
            pid,status,usage=os.wait4(job.pid,os.WNOHANG)
            now=monotonic_ns()
            if pid:
                reaped=True
                job.returncode=os.waitstatus_to_exitcode(status)
            need(now<end,'Fixed local probe exceeded its wall deadline.','MR_GOVERNANCE_TIMEOUT')
            if pid:
                return job.returncode,usage,now-started
            sleep(min(2_000_000,end-now)/1_000_000_000)
    finally:
        if not reaped:
            try:
                os.killpg(job.pid,signal.SIGKILL)
            except ProcessLookupError:
                pass
            _,status,_=os.wait4(job.pid,0)
            job.returncode=os.waitstatus_to_exitcode(status)


def run(root,spec):
    """Measure an approved native fixture under Linux per-process/file limits."""
    policy=validate(spec)
    need(sys.platform=='linux' and hasattr(os,'wait4') and Path('/usr/bin/prlimit').is_file(),
         'Linux prlimit and wait4 are required.','MR_GOVERNANCE_PLATFORM')
    expected={'cpu_seconds':policy['cpu_seconds'],'address_space_bytes':policy['address_space_mib']*1024**2,
              'open_files':policy['open_files'],'file_bytes':policy['file_bytes'],'core_bytes':0}
    keys={'cpu_seconds':'cpu','address_space_bytes':'as','open_files':'nofile',
          'file_bytes':'fsize','core_bytes':'core'}
    flags=[f'--{keys[k]}={v}:{v}' for k,v in expected.items()]
    counts=spec['samples']
    source={'colliders':[{'id':1,'box':[3,3,2,2],'layer':1,'mask':1}],
            'queries':[{'type':'overlap','box':[3,3,1,1],'mask':1} for _ in range(counts)]}
    data=json.dumps(source,separators=(',',':')).encode('ascii')
    try:
        engine=Path(root.engine).resolve(strict=True)
        with tempfile.TemporaryDirectory(prefix='mossrail-governance-') as tmp:
            work=Path(tmp)
            probe=work/'probe.json'
            probe.write_bytes(data)
            command=['/usr/bin/prlimit',*flags,'--',sys.executable,'-I','-c',_WORKER,str(engine),str(probe)]
            with (work/'receipt.jsonl').open('x+b') as output:
                status,usage,wall=wait(command,work,output,policy['deadline_ms'])
                need(status==0,'Fixed native probe failed under the specified ceilings.',
                     'MR_GOVERNANCE_CHILD',exit_code=status)
                output.seek(0)
                raw=output.read(policy['file_bytes']+1)
        need(0<len(raw)<=policy['file_bytes'],'Fixed probe output exceeded its file limit.')
        items=raw.splitlines()
        need(len(items)==2,'Fixed probe output did not contain both receipts.')
        applied,result=map(strict_json,items)
        need(applied=={k:[v,v] for k,v in expected.items()},'Kernel limits do not match the selected policy.',
             'MR_GOVERNANCE_UNVERIFIED')
        need(type(result) is dict and result.get('results')==[[1]]*counts,
             'Fixed query evidence differs from the approved fixture.','MR_GOVERNANCE_CHILD')
    except (OSError,ValueError,RecursionError) as exc:
        raise Fault('MR_GOVERNANCE_CHILD','Could not run or verify the fixed process probe.') from exc
    return {'schema':'mossrail.governance-limits/v1','operation':'physics-query','samples':counts,
            'backend':'linux-prlimit-rlimit-wait4','observed_kernel_limits':applied,
            'deadline_ms':policy['deadline_ms'],'measurements':{
                'wall_ns':wall,'cpu_user_ns':round(usage.ru_utime*1_000_000_000),
                'cpu_system_ns':round(usage.ru_stime*1_000_000_000),'max_rss_bytes':usage.ru_maxrss*1024,
                'input_bytes':len(data),'output_bytes':len(raw)},
            'isolation':{'scope':'fixed trusted operation','cgroups':False,'network_policy':'none',
                         'external_network_used':False,'storage_limit':'per-child-file-not-aggregate',
                         'rss_limit_applied':False,'address_space_limit_applied':True}}
