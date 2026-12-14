"""Local CLI adapter for native engine scheduling and checkpoint inspection."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from mossrail_document import address,decode,fail
from mossrail_specialized import execute

def need(ok,msg):
    if not ok:fail('MR_KERNEL_ADAPTER',msg)

def run(root,project,schedule,controls):
    need(type(project) is str and type(schedule) is str and type(controls) is str,
         'Kernel requires explicit workspace-relative inputs.')
    path='/'.join(address(project))
    need(path.endswith(('.json','.toml')),'Select explicit project manifest JSON/TOML.')
    manifest,_=root.read(path,1024*1024)
    schedule_bytes,_=root.read(schedule,256*1024)
    input_bytes,_=root.read(controls,256*1024)
    with TemporaryDirectory(prefix='mossrail-kernel-adapter-') as temp:
        temp=Path(temp)
        agenda=temp/'schedule.json';agenda.write_bytes(schedule_bytes)
        keys=temp/'input.json';keys.write_bytes(input_bytes)
        args=['/usr/bin/prlimit','--cpu=10','--as=1073741824','--core=0','--',
              str(root.engine),'kernel','replay',str(root.path/path),str(agenda),str(keys)]
        raw=execute(args,root.path,'kernel',22)
    result=decode(raw)
    need(type(result) is dict and result.get('schema')=='mossrail.native-kernel/v1' and
         type(result.get('scene_ticks')) is int,'Native kernel returned unexpected report.')
    need(root.read(path,1024*1024)[0]==manifest and root.read(schedule,256*1024)[0]==schedule_bytes
         and root.read(controls,256*1024)[0]==input_bytes,
         'Kernel manifest, schedule or input changed during the replay.')
    return {'schema':'mossrail.kernel-replay/v1',
            'pins':{'project_sha256':sha256(manifest).hexdigest(),'schedule_sha256':sha256(schedule_bytes).hexdigest(),
                    'input_sha256':sha256(input_bytes).hexdigest()},
            'kernel':result}
