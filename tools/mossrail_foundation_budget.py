"""Execute a bounded, credential-minimal read-only scene query comparison."""
import json
from pathlib import Path
import sys
import tempfile

from mossrail_document import Fault
from mossrail_governance_limits import wait
from scene_dependencies import strict_json

INSTALL = Path(__file__).resolve().parents[1]
SCHEMA = 'mossrail.foundation-budget/v1'
CAP = 128*1024
FIELDS=('id','parent','local','world','has_sprite','has_motion','collider2d','collider2d_world')
ENV=('LC_ALL','PATH','PYTHONDONTWRITEBYTECODE')
# This launcher is a fixed program. Only host-owned binary paths and generated
# fixture arguments follow it; no job text or credential value enters it.
_WORKER = """import ctypes as c, errno, json, os, sys
lib=c.CDLL('libseccomp.so.2')
lib.seccomp_init.argtypes=[c.c_uint32]
lib.seccomp_init.restype=c.c_void_p
lib.seccomp_rule_add.argtypes=[c.c_void_p,c.c_uint32,c.c_int,c.c_uint]
lib.seccomp_syscall_resolve_name.argtypes=[c.c_char_p]
lib.seccomp_load.argtypes=[c.c_void_p]
lib.seccomp_release.argtypes=[c.c_void_p]
names=(b'socket',b'socketpair',b'connect',b'bind',b'listen',b'accept',b'accept4',
       b'sendto',b'recvfrom',b'sendmsg',b'recvmsg',b'sendmmsg',b'recvmmsg',
       b'io_uring_setup',b'io_uring_enter',b'io_uring_register')
ctx=lib.seccomp_init(0x7fff0000)
if not ctx:
    sys.exit(10)
try:
    for name in names:
        nr=lib.seccomp_syscall_resolve_name(name)
        if nr<0 or lib.seccomp_rule_add(ctx,0x00050000|errno.EPERM,nr,0)!=0:
            sys.exit(10)
    if lib.seccomp_load(ctx)!=0:
        sys.exit(10)
finally:
    lib.seccomp_release(ctx)
keys=sorted(os.environ)
if keys!=['LC_ALL','PATH','PYTHONDONTWRITEBYTECODE']:
    sys.exit(11)
os.write(1,(json.dumps({'env_keys':keys,'socket_filter_loaded':True})+'\\n').encode('ascii'))
os.execve(sys.executable,[sys.executable,'-E','-s','-B',*sys.argv[1:]],os.environ)
"""


def need(ok,msg,code='MR_FOUNDATION_BUDGET'):
    if not ok:
        raise Fault(code,msg)


def canonical(doc):
    return json.dumps(doc,ensure_ascii=True,allow_nan=False,sort_keys=True,separators=(',',':')).encode('ascii')


def _query(root,work,label,fields,nodes,revision=None):
    args=['/usr/bin/prlimit','--fsize='+str(CAP),'--as=536870912','--core=0','--',sys.executable,
          '-I','-B','-c',_WORKER,str(INSTALL/'tools/mossrail_agent.py'),
          '--workspace',str(work),'--engine',str(Path(root.engine).absolute()),
          'query','stage.json','--limit',str(nodes),'--fields',','.join(fields)]
    if revision:
        args.extend(['--expected-revision',revision])
    with (work/label).open('x+b') as out:
        status,usage,wall=wait(args,work,out,10000)
        need(status==0,'Fixed query or network-deny/clean-environment setup failed.','MR_FOUNDATION_QUERY')
        out.seek(0)
        data=out.read(CAP+1)
    need(0<len(data)<=CAP and data.count(b'\n')==2,'Incomplete bounded query output.')
    record,raw=data.split(b'\n',1)
    proof=strict_json(record)
    need(proof=={'env_keys':list(ENV),'socket_filter_loaded':True},'Expected verified worker isolation metadata.')
    doc=strict_json(raw)
    need(type(doc) is dict and doc.get('schema')==1 and doc.get('total')==nodes
         and doc.get('next_offset') is None and type(doc.get('rows')) is list and len(doc['rows'])==nodes
         and all(type(row) is dict and set(row)==set(fields) for row in doc['rows']),
         'Unexpected query response.')
    return doc,{'bytes_on_stdout':len(raw),'canonical_bytes':len(canonical(doc)),
                'wall_ns':wall,'cpu_user_ns':round(usage.ru_utime*1_000_000_000),
                'cpu_system_ns':round(usage.ru_stime*1_000_000_000),'max_rss_bytes':usage.ru_maxrss*1024}


def run(root,spec):
    need(sys.platform=='linux','Linux native budget probe is required.')
    need(type(spec) is dict and set(spec)=={'nodes'} and type(spec['nodes']) is int and 2<=spec['nodes']<=64,
         'Expected 2–64 technical fixture nodes.')
    n=spec['nodes']
    scene={'version':1,'nodes':[{'id':f'node-{i:02d}', 'local':{'position':[i,i%5]},
                                 **({'parent':'node-00'} if i else {})} for i in range(n)]}
    try:
        with tempfile.TemporaryDirectory(prefix='mossrail-foundation-budget-') as tmp:
            work=Path(tmp)
            (work/'stage.json').write_bytes(canonical(scene))
            full,a=_query(root,work,'full.log',FIELDS,n)
            compact,b=_query(root,work,'compact.log',FIELDS[:2],n,full['revision'])
        projection={**full,'rows':[{k:row[k] for k in FIELDS[:2]} for row in full['rows']]}
        equivalent=canonical(projection)==canonical(compact)
        need(equivalent,'Compact results changed the selected projection.','MR_FOUNDATION_DIVERGENCE')
    except (OSError,ValueError,KeyError,RecursionError) as exc:
        raise Fault('MR_FOUNDATION_BUDGET','Could not verify local query evidence.') from exc
    return {'schema':SCHEMA,'operation':'scene.query','rows':n,'revision':full['revision'],'equivalent_projection':True,
            'full':a,'compact':b,'saved_canonical_bytes':a['canonical_bytes']-b['canonical_bytes'],
            'saved_stdout_bytes':a['bytes_on_stdout']-b['bytes_on_stdout'],
            'tokens_measured':None,'resource_scope':'end-to-end fixed child launcher and CLI, not scene algorithm alone',
            'isolation':{'socket_filter_loaded':True,'network':'seccomp-socket-deny','inherited_env':False,
                         'allowlisted_env_keys':list(ENV),'credential_values_recorded':False}}
