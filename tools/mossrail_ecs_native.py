"""Bounded bridge to the actual local native ECS CLI."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from mossrail_document import Fault,decode

CAP=8*1024*1024
NATIVE_CODE=re.compile(r'MR_ECS_[A-Z_]{1,48}\Z')

def invoke(engine,world,ops,scratch):
    if type(ops) is not list or len(ops)>4096 or world is not None and type(world) is not dict:
        raise Fault('MR_ECS_INPUT','Expected a snapshot or null and bounded operations.')
    doc={'version':1,'ops':ops}
    if world is not None:
        doc['world']=world
    try:
        exe=Path(engine).resolve(strict=True)
        with tempfile.TemporaryDirectory(prefix='ecs-native-',dir=scratch) as name:
            work=Path(name);source=work/'batch.json'
            encoder=json.JSONEncoder(ensure_ascii=True,allow_nan=False,separators=(',',':'))
            with source.open('xb') as handle:
                count=0
                for frag in encoder.iterencode(doc):
                    count+=len(frag)
                    if count>CAP:
                        raise Fault('MR_ECS_LIMIT','Native ECS input exceeds 8 MiB.')
                    handle.write(frag.encode('ascii'))
            with (work/'receipt.json').open('x+b') as out:
                r=subprocess.run(['/usr/bin/prlimit','--fsize='+str(CAP),'--',str(exe),'ecs','apply',str(source)],
                                 cwd=work,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.DEVNULL,
                                 env={'PATH':os.defpath,'LC_ALL':'C'},timeout=10,check=False)
                out.seek(0)
                raw=out.read(CAP+1)
        if not 0<len(raw)<=CAP:
            raise Fault('MR_ECS_NATIVE','Missing or oversized native ECS receipt.')
        reply=decode(raw)
        if type(reply) is dict and reply.get('ok') is False and r.returncode==2:
            code,message,index=(reply.get(k) for k in ('code','message','operation_index'))
            if type(code) is str and NATIVE_CODE.fullmatch(code) and type(message) is str and type(index) is int and 0<=index<=len(ops):
                cleaned=''.join(c if c.isprintable() else ' ' for c in message[:240])
                raise Fault(code,cleaned or 'Native ECS batch rejected.',operation_index=index)
        if (r.returncode!=0 or type(reply) is not dict or reply.get('ok') is not True or reply.get('version')!=1
                or type(reply.get('results')) is not list or len(reply['results'])!=len(ops)
                or type(reply.get('world')) is not dict):
            raise Fault('MR_ECS_NATIVE','Invalid native ECS receipt.')
        return reply
    except subprocess.TimeoutExpired:
        raise Fault('MR_ECS_TIMEOUT','Native ECS deadline exceeded.') from None
    except (OSError,ValueError,TypeError,RecursionError):
        raise Fault('MR_ECS_NATIVE','Could not run or read native ECS batch.') from None
