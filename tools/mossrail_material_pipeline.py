"""Versioned shader material build, in-process CAS reload and source export."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

from mossrail_document import Fault, decode, encode, fail
from mossrail_shader_graph import compile_graph,name

MAX_RECIPE=96*1024
TARGETS=('gles','desktop')
FIELDS={'schema','graph','includes','instances','compute'}

def need(ok,message,code='MR_SHADER_MATERIAL'):
    if not ok:
        fail(code,message)

def vector(x,n,limit,integers):
    return type(x) is list and len(x)==n and all(
        (type(i) is int if integers else type(i) in (int,float)) and 0<=i<=limit for i in x)

def validate(recipe):
    need(type(recipe) is dict and recipe.keys()==FIELDS and recipe['schema']=='mossrail.material-graph/v1',
         'Expected the exact v1 material recipe.')
    params=recipe['instances']
    need(type(params) is list and 1<=len(params)<=8,'Provide one to eight material instances.')
    ids=set()
    for row in params:
        need(type(row) is dict and row.keys()=={'id','tint','texel'} and name(row['id']) and row['id'] not in ids
             and vector(row['tint'],4,1,False) and vector(row['texel'],4,255,True),
             'Invalid shader instance ID, vec4 tint or RGBA8 material texture.')
        ids.add(row['id'])
    c=recipe['compute']
    if c is not None:
        need(type(c) is dict and c.keys()=={'samples','scale','bias'} and type(c['samples']) is list
             and 1<=len(c['samples'])<=64 and vector(c['samples'],len(c['samples']),65535,True)
             and vector([c['scale'],c['bias']],2,65535,True),'Invalid compute samples or unsigned factors.')
    return params,c

def worker(request):
    path=Path(__file__).with_name('mossrail_shader_worker.py')
    prlimit=shutil.which('prlimit',path='/usr/bin:/bin')
    need(prlimit is not None,'The bounded software shader worker requires local prlimit.','MR_SHADER_BACKEND')
    env={'PATH':os.defpath,'EGL_PLATFORM':'surfaceless','LIBGL_ALWAYS_SOFTWARE':'1',
         'LP_NUM_THREADS':'2','MESA_SHADER_CACHE_DISABLE':'true','LANG':'C.UTF-8'}
    try:
        r=subprocess.run([prlimit,'--as=2147483648','--cpu=14','--',sys.executable,str(path)],
                         input=encode(request),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                         env=env,timeout=18,check=False)
    except (OSError,subprocess.TimeoutExpired):
        fail('MR_SHADER_BACKEND','Software shader preview unavailable or over deadline.')
    need(r.returncode==0 and len(r.stdout)<=262144,'Shader worker failed.','MR_SHADER_BACKEND')
    result=decode(r.stdout)
    if not result.get('ok'):
        d=result['diagnostic']
        raise Fault(d['code'],d['message'],**{k:v for k,v in d.items() if k not in ('code','message')})
    return result['targets']

def build(recipe):
    params,c=validate(recipe)
    sources={t:compile_graph(recipe['graph'],t,recipe['includes']) for t in TARGETS}
    targets=worker({'sources':sources,'instances':params,'compute':c})
    # Compare real dispatch outputs to integer arithmetic independently.
    if c is not None:
        want=[(n*c['scale']+c['bias'])&0xffffffff for n in c['samples']]
        need(all(targets[t]['compute']['values']==want for t in TARGETS),
             'Compute storage buffer disagrees with the exact model.','MR_SHADER_COMPUTE')
    for inst in params:
        for key in ('rgba','adjacent_rgba'):
            pixels=[targets[t]['instances'][inst['id']][key] for t in TARGETS]
            need(all(abs(a-b)<=1 for a,b in zip(*pixels)),
                 'Software target previews disagree on RGBA8 output.','MR_SHADER_TARGET_DIFF')
    return {'targets':targets,'sources':{f'{t}-{k}':v for t,row in sources.items() for k,v in row.items()}}

def run(workspace,recipe,reload,source):
    from mossrail_shader_session import Session
    need(type(reload) is list and len(reload)<=4,'At most four ordered material reloads per run.')
    session=Session(build)
    one=session.apply(decode(workspace.read(recipe,MAX_RECIPE)[0]),None)
    if not one['accepted']:
        d=one['diagnostic']
        raise Fault(d['code'],d['message'])
    history=[]
    revision=one['revision'];active=one['active']
    for path in reload:
        # Failed recipe bodies leave the current revision usable.
        try:
            r=session.apply(decode(workspace.read(path,MAX_RECIPE)[0]),revision)
        except Fault as exc:
            r={'accepted':False,'revision':revision,'active':active,'diagnostic':exc.data}
        revision,active=r['revision'],r['active']
        history.append(r)
    if source is not None:
        need(source in active['sources'],'Unknown shaders export key.')
        return active['sources'][source].encode('utf-8')
    return {'schema':'mossrail.material-report/v1','revision':revision,'active':active,'history':history}
