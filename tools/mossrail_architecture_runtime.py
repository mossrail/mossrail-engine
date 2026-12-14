"""Architectural evidence from local CLI contracts and real headless timings."""
import os
from pathlib import Path
import subprocess
import tempfile

from mossrail_document import Fault
from scene_dependencies import strict_json
from mossrail_specialized_diag import runtime

INSTALL = Path(__file__).resolve().parents[1]
SCHEMA = 'mossrail.architecture-runtime/v1'
CAP = 128*1024


def need(ok, msg):
    if not ok:
        raise Fault('MR_ARCHITECTURE_RUNTIME',msg)


def _cli(root, work, op, leaf):
    out, err = work/'stdout', work/'stderr'
    with out.open('w+b') as stdout, err.open('w+b') as stderr:
        result=subprocess.run(['/usr/bin/prlimit','--fsize='+str(CAP),'--',str(INSTALL/'mossrail'),
                               '--workspace',str(work),'--engine',str(Path(root.engine).absolute()),op,leaf],
                              cwd=work,env={'PATH':os.defpath,'LC_ALL':'C','PYTHONDONTWRITEBYTECODE':'1'},
                              stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,timeout=15)
        stdout.seek(0); stderr.seek(0)
        return result.returncode,stdout.read(CAP+1),stderr.read(CAP+1)


def diagnostics(root):
    inspected=[]
    try:
        with tempfile.TemporaryDirectory(prefix='mossrail-architecture-runtime-') as scratch:
            work=Path(scratch)
            (work/'stage.json').write_text('{"version":1,"nodes":[{"id":"local-node"}]}',encoding='ascii')
            for op in ('inspect','validate'):
                success,stdout,stderr=_cli(root,work,op,'stage.json')
                need(success==0 and not stderr and 0<len(stdout)<=CAP and type(strict_json(stdout)) is dict,
                     'Valid local scene did not produce a structured success receipt.')
                status,stdout,stderr=_cli(root,work,op,'absent.json')
                need(status==4 and not stdout and 0<len(stderr)<=CAP,
                     'Missing local scene changed its exit status or diagnostic stream.')
                doc=strict_json(stderr)
                need(type(doc) is dict and doc.get('ok') is False and type(doc.get('diagnostics')) is list
                     and len(doc['diagnostics'])==1,'Missing local scene did not produce one diagnostic.')
                row=doc['diagnostics'][0]
                need(type(row) is dict and row.get('code')=='MR_IO' and row.get('severity')=='error'
                     and type(row.get('message')) is str and bool(row['message']),
                     'Missing local scene changed its machine-readable diagnostic.')
                inspected.append({'operation':op,'success_exit':success,'missing_exit':status,
                                  'diagnostic':{'code':row['code'],'severity':row['severity'],'stream':'stderr'}})
    except (OSError,ValueError,subprocess.SubprocessError,RecursionError) as exc:
        raise Fault('MR_ARCHITECTURE_RUNTIME','Could not verify local CLI evidence.') from exc
    return inspected


def optional(mode):
    if mode=='disabled':
        return {'status':'disabled','required_by_headless':False,'measurement':None}
    try:
        from mossrail_profiler import software_timer
        evidence=software_timer()
    except Fault as exc:
        code=exc.data.get('code')
        if code!='MR_PROFILE_GL_TIMER' and not (type(code) is str and code.startswith('MR_SHADER_COMPUTE_')):
            raise
        return {'status':'unavailable','required_by_headless':False,'measurement':None,'diagnostic_code':code}
    need(type(evidence) is dict and evidence.get('workload_verified') is True
         and type(evidence.get('elapsed_ns')) is list and len(evidence['elapsed_ns'])==7
         and all(type(n) is int and n>=0 for n in evidence['elapsed_ns']),
         'Optional backend returned unsupported timing evidence.')
    return {'status':'available','required_by_headless':False,'measurement':evidence}


def run(root,spec):
    need(type(spec) is dict and set(spec)=={'frames','optional'}
         and type(spec['frames']) is int and 1<=spec['frames']<=120
         and spec['optional'] in ('disabled','auto'),'Expected bounded headless frames and optional backend mode.')
    cli=diagnostics(root)
    performance=runtime(root,spec['frames'])
    timing=performance['frame_times']
    need(timing['count']==spec['frames'] and all(type(timing[field]) is int and timing[field]>=0
         for field in ('p50_ns','p95_ns','max_ns')),'Headless runtime lacks measured integer frame spans.')
    return {'schema':SCHEMA,'diagnostics':cli,'performance':performance,'optional':optional(spec['optional']),
            'external_network_used':False,'temporary_outputs_only':True}
