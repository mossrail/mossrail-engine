"""Typed, offline workbench over known Mossrail tool entry points."""
import csv
from hashlib import sha256
import importlib
import io
import json
import os
from pathlib import Path
import re
import selectors
import signal
import subprocess
import time

from mossrail_document import address, decode, encode, fail, nofollow_dir

BASE = Path(__file__).resolve().parents[1]
GROUPS = ('art','design','world','media','diag','ops')
KEY = re.compile('[a-z][a-z0-9-]{0,63}')
TOKEN = re.compile(r'\{([a-z][a-z0-9_-]{0,47})\}')
TOOL_JOB = 'mossrail.specialized-job/v1'
MAX_OUTPUT = 4 * 1024 * 1024

def need(ok,code,msg,**detail):
    if not ok:
        fail('MR_SPECIALIZED_'+code,msg,**detail)

def key(v):
    return type(v) is str and KEY.fullmatch(v) is not None

def registry():
    out={}
    for group in GROUPS:
        entries=importlib.import_module('mossrail_specialized_'+group).TOOLS
        for ident,e in entries.items():
            defs=e.get('sample',{})
            fmt=e.get('format','json')
            argv=e.get('argv')
            handler=e.get('handler')
            need(key(ident) and ident not in out and isinstance(e.get('title'),str) and type(defs) is dict
                 and fmt in ('json','html','csv') and (argv is None) != (handler is None),
                 'CATALOG','Invalid or duplicate installed tool descriptor.')
            if argv is not None:
                need(type(argv) is list and 1<=len(argv)<=28 and all(type(x) is str for x in argv)
                     and e.get('backend','mossrail') in ('mossrail','engine')
                     and set(TOKEN.fullmatch(x)[1] for x in argv if TOKEN.fullmatch(x)) == set(defs),
                     'CATALOG','Installed tool templates and parameter names differ.',tool=ident)
            else:
                need(callable(handler) and fmt=='json','CATALOG','Inspector handler must return JSON.')
            types=e.get('types',{})
            need(type(types) is dict and types.keys() <= defs.keys(),'CATALOG','Unexpected installed parameter type.')
            out[ident]={**e,'group':group,'sample':defs}
    return out

def catalog(entries=None):
    entries=registry() if entries is None else entries
    return {'schema':'mossrail.specialized-catalog/v1','tools':[
        {'id':ident,'group':e['group'],'title':e['title'],'format':e.get('format','json'),
         'job':{'schema':TOOL_JOB,'tool':ident,'parameters':e['sample']},
         'parameters':{p:e.get('types',{}).get(p,'file') for p in e['sample']}}
        for ident,e in entries.items()]}

def execute(argv,cwd,tool,timeout=30):
    """Drain pipes with hard output/time caps; no shell or inherited credentials."""
    env={'PATH':'/usr/local/bin:/usr/bin:/bin','LC_ALL':'C.UTF-8','PYTHONDONTWRITEBYTECODE':'1',
         'MESA_SHADER_CACHE_DISABLE':'true','LIBGL_ALWAYS_SOFTWARE':'1'}
    with subprocess.Popen(argv,cwd=cwd,env=env,stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True) as proc:
        buffers={'out':bytearray(),'err':bytearray()}
        deadline=time.monotonic()+timeout
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout,selectors.EVENT_READ,'out')
                selector.register(proc.stderr,selectors.EVENT_READ,'err')
                while selector.get_map():
                    left=deadline-time.monotonic()
                    need(left>0,'TIMED_OUT','Local tool exceeded its preview time.',tool=tool)
                    for fd,_ in selector.select(left):
                        chunk=os.read(fd.fd,65536)
                        if not chunk:
                            selector.unregister(fd.fileobj)
                            continue
                        buf=buffers[fd.data]
                        buf.extend(chunk)
                        need(len(buf)<=(MAX_OUTPUT if fd.data=='out' else 16384),'OUTPUT','Local tool exceeded its output cap.',tool=tool)
            status=proc.wait(timeout=max(0.,deadline-time.monotonic()))
        except subprocess.TimeoutExpired:
            fail('MR_SPECIALIZED_TIMED_OUT','Local tool exceeded its preview time.',tool=tool)
        finally:
            if proc.poll() is None:
                try:
                    os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
    need(status==0,'BACKEND','Local tool rejected its inputs.',tool=tool,exit=status,
         diagnostic=bytes(buffers['err']).decode('utf-8','replace')[:1200])
    return bytes(buffers['out'])

def parse_request(job, tool, entry):
    need(type(job) is dict and set(job)=={'schema','tool','parameters'} and job['schema']==TOOL_JOB
         and job['tool']==tool and type(job['parameters']) is dict and job['parameters'].keys()==entry['sample'].keys(),
         'JOB','Use the tool job schema and its exact parameter names.',tool=tool)
    return job['parameters']

def pins(root, params, entry, tool):
    result={}
    definitions=entry.get('types',{})
    for k,v in params.items():
        typ=definitions.get(k,'file')
        if typ in ('file','file-or-null','directory'):
            if typ=='file-or-null' and v is None:
                continue
            # A child parameter can never become a flag, absolute path or escape the workspace.
            need(type(v) is str and not v.startswith('-'),'PARAMETER','Expected a relative input file or directory.',tool=tool,key=k)
            names=address(v)
            if typ=='directory':
                fd=os.dup(root.root)
                try:
                    for name in names:
                        child=nofollow_dir(fd,name)
                        os.close(fd)
                        fd=child
                    stat=os.fstat(fd)
                    result[k]={'path':v,'kind':'directory','identity':[stat.st_dev,stat.st_ino,stat.st_mtime_ns]}
                finally:
                    os.close(fd)
            else:
                data,_=root.read(v,16*1024**2)
                result[k]={'path':v,'sha256':sha256(data).hexdigest(),'bytes':len(data)}
        elif typ=='label':
            need(type(v) is str and re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,63}',v),
                 'PARAMETER','Expected a simple local label.',tool=tool,key=k)
        elif typ=='sha256-or-null':
            need(v is None or type(v) is str and re.fullmatch('[0-9a-f]{64}',v),
                 'PARAMETER','Expected a lowercase SHA-256 or null.',tool=tool,key=k)
        elif typ=='json':
            need(len(encode(v))<=4096,'PARAMETER','Inline editor parameter out of bounds.',tool=tool,key=k)
        else:
            need(type(typ) is dict and typ.keys()=={'min','max'} and type(v) is int and typ['min']<=v<=typ['max'],
                 'PARAMETER','Invalid bounded numeric tool parameter.',tool=tool,key=k)
    return result

def payload(raw, fmt, tool):
    if fmt=='json':
        value=decode(raw)
        need(type(value) in (dict,list),'RECEIPT','Expected tool result object or list.',tool=tool)
        return value
    try:
        t=raw.decode('utf-8')
    except UnicodeDecodeError:
        fail('MR_SPECIALIZED_RECEIPT','Expected UTF-8 tool output.',tool=tool)
    if fmt=='html':
        need(t.lower().lstrip().startswith('<!doctype html'),'RECEIPT','Expected compiled standalone HTML.',tool=tool)
        # Never mount tool-supplied HTML in the editor inspector: cell contents are plain text.
        return {'content_type':'text/html','bytes':len(raw),'note':'Use --raw to export the standalone HTML.'}
    table=list(csv.reader(io.StringIO(t,newline=''),strict=True))
    need(1<=len(table)<=4096 and 1<=len(table[0])<=96 and all(len(r)==len(table[0]) for r in table),
         'RECEIPT','Invalid rectangular CSV tool result.',tool=tool)
    return {'columns':table[0],'rows':table[1:]}

def run(root,tool,job_path=None,use_sample=False,raw_output=False):
    entries=registry()
    need(key(tool) and tool in entries,'TOOL','Unknown installed specialized tool.')
    entry=entries[tool]
    need(bool(job_path)!=bool(use_sample),'JOB','Select exactly one of --job or --sample.',tool=tool)
    job=decode(root.read(job_path,65536)[0]) if job_path else {'schema':TOOL_JOB,'tool':tool,'parameters':entry['sample']}
    params=parse_request(job,tool,entry)
    before=pins(root,params,entry,tool)
    if 'handler' in entry:
        raw=encode(entry['handler'](root,**params))
        need(len(raw)<=MAX_OUTPUT,'OUTPUT','Local tool exceeded its output cap.',tool=tool)
    else:
        native=entry.get('backend')=='engine'
        argv=[str(root.engine)] if native else [str(BASE/'mossrail'),'--workspace',str(root.path),'--engine',str(root.engine)]
        for token in entry['argv']:
            m=TOKEN.fullmatch(token)
            argv.append(str(params[m[1]]) if m else token)
        raw=execute(argv,root.path,tool,entry.get('timeout',30))
    after=pins(root,params,entry,tool)
    need(before==after,'STALE','A preview input changed during execution.',tool=tool)
    fmt=entry.get('format','json')
    parsed=payload(raw,fmt,tool)
    schema=entry.get('schema')
    need(schema is None or type(parsed) is dict and parsed.get('schema')==schema,
         'RECEIPT','Unexpected registered tool result schema.',tool=tool)
    if raw_output:
        return raw
    return encode({'schema':'mossrail.specialized-receipt/v1','tool':tool,'group':entry['group'],
                   'format':fmt,'mode':'preview','input_pins':before,'result_sha256':sha256(raw).hexdigest(),
                   'result':parsed})
