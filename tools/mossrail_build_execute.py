"""Run only shipped Make targets and a freestanding compiler probe."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import stat
import struct
import subprocess
import tempfile
from time import monotonic_ns
from mossrail_document import Fault
from mossrail_build_identity import fingerprint, file_identity
from mossrail_build_profiles import plan as validated_plan

SOURCE=Path(__file__).resolve().parents[1]
FREESTANDING='fixtures/build-system/freestanding-probe.cpp'
MAKE=Path('/usr/bin/make')
PRLIMIT='/usr/bin/prlimit'
ENV={'PATH':'/usr/bin:/bin','LC_ALL':'C','TZ':'UTC','HOME':'/nonexistent','SOURCE_DATE_EPOCH':'0'}
SAFE=re.compile(r'/[A-Za-z0-9_./-]+\Z')
ARCH={'x86_64':(2,62),'aarch64':(2,183),'i686':(1,3)}
LIMIT=128*1024**2

def need(ok,message,code='MR_BUILD_EXECUTE'):
    if not ok: raise Fault(code,message)

def private(path):
    path=Path(os.path.abspath(path))
    need(SAFE.fullmatch(str(path)) and path.resolve()==path,'Cache must use an unaliased shell-safe absolute path.','MR_BUILD_CACHE')
    try:
        path.mkdir(mode=0o700,exist_ok=True);info=path.lstat()
    except OSError:
        raise Fault('MR_BUILD_CACHE','Cannot open or create private cache.') from None
    need(stat.S_ISDIR(info.st_mode) and info.st_uid==os.geteuid() and not info.st_mode&0o077,
         'Cache must be a private directory owned by the host user.','MR_BUILD_CACHE')
    return path

def command(args,directory,deadline):
    with tempfile.TemporaryFile(dir=directory) as log:
        try:
            proc=subprocess.Popen([PRLIMIT,'--as=3221225472','--cpu=180','--fsize='+str(LIMIT),'--core=0','--',*args],
                                   cwd=SOURCE,env=ENV,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                                   start_new_session=True)
        except OSError:
            raise Fault('MR_BUILD_TOOLCHAIN','Fixed tool or resource limiter unavailable.') from None
        try: status=proc.wait(timeout=deadline)
        except subprocess.TimeoutExpired:
            try: os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError: pass
            proc.wait()
            raise Fault('MR_BUILD_TIMEOUT','Local build exceeded deadline.') from None
        log.seek(0);out=log.read(4096).decode('utf-8','replace')
        if status: raise Fault('MR_BUILD_FAILED','Fixed local toolchain rejected the build.',detail=out[:700])
        return out

def elf(path,arch,relocatable):
    with path.open('rb') as h: data=h.read(64)
    kind,machine=ARCH[arch]
    need(len(data)>20 and data[:4]==b'\x7fELF' and data[4:6]==bytes((kind,1)),'Unexpected ELF word size or encoding.')
    typ,isa=struct.unpack_from('<HH',data,16)
    need(isa==machine and (typ==1 if relocatable else typ in (2,3)),'Built ELF does not match planned architecture.')
    return {'class_bits':32 if kind==1 else 64,'machine':isa,'relocatable':relocatable}

def provenance(exe,root):
    path=exe.resolve(strict=True)
    need(path.parent==Path('/usr/bin'),'Fixed compiler is not installed in trusted system path.','MR_BUILD_TOOLCHAIN')
    receipt={'driver':{'name':path.name,'version':command([str(exe),'--version'],root,8).splitlines()[0],**file_identity(path)},
             'make':file_identity(MAKE.resolve(strict=True))}
    for name in ('cc1plus','as','ld'):
        line=command([str(exe),'-print-prog-name='+name],root,8).strip()
        p=Path(line) if '/' in line else Path('/usr/bin')/line
        real=p.resolve(strict=True)
        need(real.is_relative_to('/usr/bin') or real.is_relative_to('/usr/lib/gcc') or real.is_relative_to('/usr/libexec/gcc') or real.is_relative_to('/usr/aarch64-linux-gnu/bin'),
             'Toolchain component path is not trusted.','MR_BUILD_TOOLCHAIN')
        receipt[name]={'name':real.name,**file_identity(real)}
    return receipt

def execute(plan,cache_root,*,mode='incremental',target='engine'):
    need(SAFE.fullmatch(str(SOURCE)),'Trusted source root cannot be interpolated into Make flags safely.')
    need(mode in ('full','incremental') and target in ('engine','probe'),'Invalid build mode or target.')
    need(plan==validated_plan(plan['profile'],plan['toolchain'],plan['arch'],plan['jobs'],target),'Invalid fixed build plan.')
    arch,profile,jobs=(plan[k] for k in ('arch','profile','jobs'))
    variables=plan['make_vars'];cross32=arch=='i686';exe=Path(plan['compiler'])
    need(exe.is_file() and os.access(exe,os.X_OK),'Fixed compiler is not installed.','MR_BUILD_TOOLCHAIN')
    root=private(cache_root);source=fingerprint(SOURCE)
    try: deps=provenance(exe,root)
    except OSError: raise Fault('MR_BUILD_TOOLCHAIN','Fixed compiler components unavailable.') from None
    config={'profile':profile,'toolchain':plan['toolchain'],'arch':arch,'target':target,'variables':variables,
            'dependencies':deps,'source_sha256':source['sha256']}
    cache_key=hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    folder=private(root/cache_key);artifact=folder/plan['artifact']
    lock=os.open(folder/'.lock',os.O_CREAT|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_RDWR,0o600)
    try:
        info=os.fstat(lock)
        need(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and info.st_uid==os.geteuid(),'Invalid build lock.','MR_BUILD_CACHE')
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: raise Fault('MR_BUILD_BUSY','Another build owns this cache slot.') from None
        def stamps():
            out={}
            for p in sorted(folder.rglob('*')):
                q=p.lstat()
                need(not stat.S_ISLNK(q.st_mode) and q.st_uid==os.geteuid() and
                     (stat.S_ISDIR(q.st_mode) or stat.S_ISREG(q.st_mode) and q.st_nlink==1),
                     'Unexpected cache file or alias.','MR_BUILD_CACHE')
                if p.suffix=='.o' or p==artifact: out[str(p.relative_to(folder))]=(q.st_mtime_ns,q.st_ino)
            return out
        before=stamps(); receipt=folder/'.receipt.json'
        if mode=='incremental' and before:
            try:
                fd=os.open(receipt,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
                with os.fdopen(fd,'rb') as saved:
                    part=saved.read(256*1024+1)
                pinned=json.loads(part)
                need(len(part)<=256*1024 and pinned=={key:file_identity(folder/key) for key in before},
                     'Build cache changed. Use --mode full or a new cache.','MR_BUILD_CACHE')
            except (OSError,ValueError,RecursionError):
                raise Fault('MR_BUILD_CACHE','Missing or invalid cache receipt. Use --mode full or a new cache.') from None
        started=monotonic_ns();prefix_map=f'-ffile-prefix-map={SOURCE}=/mossrail'
        # Unpinned make dependency files are never read from operator-provided storage.
        # All shipped content inputs are in the cache key, independent of mtime.
        if cross32:
            if mode=='full' or artifact.name not in before:
                part=folder/'freestanding-probe.part'
                try:
                    command([str(exe),'-std=c++20',*variables['CXXFLAGS'].split(),prefix_map,
                             '-c',FREESTANDING,'-o',str(part)],folder,20)
                    elf(part,arch,True);os.replace(part,artifact)
                finally: part.unlink(missing_ok=True)
        else:
            command([str(MAKE),'-rR','--no-print-directory',f'-j{jobs}',*(['-B'] if mode=='full' else []),
                     'MOSSRAIL_DEPFILE_INCLUDE=0',f'BUILD_DIR={folder}',f'CXX={exe}',
                     f'CXXFLAGS={variables["CXXFLAGS"]} {prefix_map}',f'LDFLAGS={variables["LDFLAGS"]}',str(artifact)],folder,900)
        after=stamps();changed=[key for key in after if after[key]!=before.get(key)]
        need(artifact.name in after,'Build did not produce requested artifact.')
        if fingerprint(SOURCE)!=source:
            # Invalidate the entire slot: old dependencies may have been rebuilt
            # with inconsistent source versions while Make was active.
            for key in after: (folder/key).unlink()
            raise Fault('MR_BUILD_SOURCE_CHANGED','Source changed during the build; retry against the new snapshot.')
        pinned={key:file_identity(folder/key) for key in after}
        product=pinned[artifact.name]
        with tempfile.NamedTemporaryFile(dir=folder,prefix='.receipt-',delete=False) as f:
            temp=Path(f.name)
            try:
                f.write(json.dumps(pinned,sort_keys=True,separators=(',',':')).encode());f.flush();os.fsync(f.fileno())
                os.replace(temp,receipt)
            finally:temp.unlink(missing_ok=True)
        return {'schema':'mossrail.build-report/v1','artifact':artifact,**product,'elf':elf(artifact,arch,cross32),
                'cache_key':cache_key,'rebuilt_objects':sum(p.endswith('.o') for p in changed),'cache_hit':not changed,
                'changed':changed,'mode':mode,'target':target,'profile':profile,'arch':arch,'toolchain':plan['toolchain'],
                'make_vars':variables,'duration_ms':(monotonic_ns()-started)//1_000_000,'source_sha256':source['sha256'],
                'source':source,'compiler':deps['driver'],'dependencies':deps,'artifacts':{artifact.name:product}}
    finally: os.close(lock)
