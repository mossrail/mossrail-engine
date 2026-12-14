"""Prove compatible native replay across pinned legacy JSON, TOML and manifest v1."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import tomllib

from asset_inventory import InventoryError
from mossrail_document import Workspace,address,decode,fail
from mossrail_project_kit import ProjectError,run as kit
from scene_dependencies import ref_path

CAP=8*1024**2
INPUT=1024**2
FILE=re.compile(r'(?:project\.json|input\.json|(?:sprites|sfx|music)/[A-Za-z0-9_-]{1,80}\.(?:json|mml|txt))')

def need(ok,message):
    if not ok:fail('MR_FOUNDATION_COMPAT',message)

def toml(value,depth=0):
    need(depth<=16 and value is not None,'Legacy format cannot safely represent this data.')
    if type(value) is dict:
        return '{'+', '.join(json.dumps(k,ensure_ascii=False)+' = '+toml(v,depth+1) for k,v in value.items())+'}'
    if type(value) is list:
        return '['+', '.join(toml(v,depth+1) for v in value)+']'
    return json.dumps(value,ensure_ascii=False,allow_nan=False)

def execute(engine,folder,*args):
    p=subprocess.run(['/usr/bin/prlimit',f'--fsize={CAP}','--cpu=10','--as=1073741824','--core=0','--',
                      str(engine),*map(str,args)],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL,env={'PATH':os.defpath,'LC_ALL':'C'},cwd=folder,timeout=15)
    need(p.returncode==0,'The selected native compatibility replay was rejected.')

def replay(engine,folder,p,label,frames,control):
    out=folder/label
    execute(engine,folder,'--project',p,'--frames',frames,'--input',control,'--headless',1,'--ecs',1,'--out',out)
    with (out/'telemetry.json').open('rb') as stream:
        telem=stream.read(CAP+1)
    with (out/'world.ecs.json').open('rb') as stream:
        state=stream.read(CAP+1)
    need(0<len(telem)<=CAP and 0<len(state)<=CAP,'Replay produced invalid-sized evidence.')
    rows=decode(telem).get('frames')
    need(type(rows) is list and len(rows)==frames and type(rows[-1]) is dict,'Native telemetry has unexpected frame count.')
    return (telem,state),{'telemetry_sha256':sha256(telem).hexdigest(),'ecs_sha256':sha256(state).hexdigest(),
                          'goal':rows[-1].get('goal') is True}

def run(root,spec):
    if not isinstance(root,Workspace):
        p=Path(root)
        with Workspace(p,p/'build/engine',read_only=True) as w:
            return run(w,spec)
    need(type(spec) is dict and spec.keys()=={'project','project_id','frames','files'},'Expected exact compatibility plan.')
    project,pid,frames,entries=(spec[k] for k in ('project','project_id','frames','files'))
    need(type(pid) is str and re.fullmatch(r'[a-z][a-z0-9-]{0,63}',pid) and type(frames) is int and 1<=frames<=360
         and type(entries) is list and 2<=len(entries)<=64,'Project label, number of ticks or file budget is invalid.')
    address(project)
    pins={}
    for row in entries:
        need(type(row) is dict and row.keys()=={'path','sha256'} and type(row['path']) is str and FILE.fullmatch(row['path'])
             and row['path'] not in pins and type(row['sha256']) is str and re.fullmatch(r'[a-f0-9]{64}',row['sha256']),
             'Expected fixed local project source, input and approved asset pins.')
        pins[row['path']]=row['sha256']
    need({'project.json','input.json'}<=pins.keys(),'Compatibility probe needs the project and input JSON.')
    try:
        ref_path(project)
        with TemporaryDirectory(prefix='mossrail-compat-') as work:
            folder=Path(work);stage=folder/'game';stage.mkdir(mode=0o700);total=0
            for rel,pin in sorted(pins.items()):
                src=project+'/'+rel;ref_path(src)
                raw,_=root.read(src,INPUT)
                total+=len(raw)
                need(total<=CAP and sha256(raw).hexdigest()==pin,'Pinned source changed or exceeds staging cap.')
                out=stage/rel;out.parent.mkdir(parents=True,exist_ok=True)
                with out.open('xb') as f:f.write(raw)
            first=stage/'project.json';old=stage/'project.toml';control=stage/'input.json';manifest=stage/'mossrail.toml'
            data=decode(first.read_bytes())
            need(type(data) is dict and type(data.get('version')) is int and data['version']==1,'Expected a legacy v1 project.')
            serialized='\n'.join(json.dumps(k,ensure_ascii=False)+' = '+toml(v) for k,v in data.items())+'\n'
            need(len(serialized.encode('utf-8'))<=INPUT and json.dumps(tomllib.loads(serialized),sort_keys=True)==json.dumps(data,sort_keys=True),
                 'Converted legacy TOML changes project semantics.')
            old.write_text(serialized,encoding='utf-8')
            migrated=kit(stage,'migrate',project_id=pid,entry='project.json')
            need(migrated.get('status')=='migrated','Project Kit did not create a manifest.')
            manifest_sha=sha256(manifest.read_bytes()).hexdigest()
            execute(root.engine,folder,'--validate',manifest)
            samples={};base=None
            for mode,path in [('legacy_json',first),('legacy_toml',old),('manifest_v1',manifest)]:
                what,samples[mode]=replay(root.engine,folder,path,mode,frames,control)
                if base is None:base=what
                need(what==base,'Native state or telemetry differs across entry formats.')
    except (OSError,InventoryError,ProjectError,subprocess.SubprocessError,ValueError,RecursionError):
        fail('MR_FOUNDATION_COMPAT','Could not verify backward compatibility in the isolated project.')
    return {'schema':'mossrail.foundation-compat/v1','equivalent':True,'frames':frames,'source_files':len(pins),
            'source_bytes':total,'manifest_sha256':manifest_sha,'modes':samples}
