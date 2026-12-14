"""Local version-1 scene operations with a crash-recoverable, revision-checked journal."""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import tempfile
import time
import unicodedata

SCENE_LIMIT=8*1024*1024
RPC_LIMIT=512*1024
STATE_LIMIT=64*1024*1024
REV=re.compile(r'[0-9a-f]{64}\Z')
TX=re.compile(r'[0-9]{20}-[a-f0-9]{16}\Z')
DIR_FLAGS=os.O_RDONLY|os.O_NOFOLLOW|os.O_DIRECTORY|os.O_CLOEXEC
READ_FLAGS=os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC


class Fault(Exception):
    def __init__(self,code,message,**extra):
        super().__init__(message)
        self.data={"code":code,"severity":"error","message":message,**extra}


def fail(code,message,**extra):
    raise Fault(code,message,**extra)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return (json.dumps(obj,ensure_ascii=False,sort_keys=False,separators=(',',':'),allow_nan=False)+'\n').encode('utf-8')


def _pairs(items):
    x={}
    for k,v in items:
        if k in x:
            fail('MR_JSON_DUPLICATE','Duplicate JSON key.',key=k[:128])
        x[k]=v
    return x


def decode(data):
    def invalid_constant(_):
        fail('MR_JSON_INVALID','JSON numbers must be finite.')
    def parse_float(s):
        n=float(s)
        if abs(n)==float('inf'):
            fail('MR_JSON_INVALID','JSON number is out of range.')
        return n
    try:
        return json.loads(data.decode('utf-8'),object_pairs_hook=_pairs,
                          parse_float=parse_float,parse_constant=invalid_constant)
    except (UnicodeError,ValueError,RecursionError) as e:
        fail('MR_JSON_INVALID',str(e)[:220])


def address(s):
    if not isinstance(s,str) or not (0<len(s)<=512) or s.startswith('/') or '\\' in s or ':' in s:
        fail('MR_PATH','Use a relative, slash-separated workspace path.')
    words=s.split('/')
    if len(words)>24 or any(p in ('','.','..') or p.startswith('.') or
                            len(p.encode('utf-8',errors='replace'))>180 or
                            any(ord(c)<32 or ord(c)==127 or 0xd800<=ord(c)<=0xdfff for c in p) for p in words):
        fail('MR_PATH','Hidden paths, empty components and traversal are not allowed.')
    return words


def nofollow_dir(parent,name,create=False):
    if create:
        try:
            os.mkdir(name,mode=0o700,dir_fd=parent)
            os.fsync(parent)
        except FileExistsError:
            pass
    return os.open(name,DIR_FLAGS,dir_fd=parent)


def read_at(fd,name,max_bytes=SCENE_LIMIT,private_link=False,*,watch=False):
    with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as f:
        info=os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode):
            fail('MR_PATH','Only regular files are supported.')
        if watch and info.st_nlink==0:
            fail('MR_WATCH_REPLACED','Scene was replaced while opening its revision.')
        if private_link and info.st_nlink!=1:
            fail('MR_PATH','Hardlinked workspace inputs are not supported.')
        if info.st_size>max_bytes:
            fail('MR_LIMIT','Input exceeds the byte limit.',limit=max_bytes)
        data=f.read(max_bytes+1)
        if len(data)>max_bytes:
            fail('MR_LIMIT','Input exceeds the byte limit.',limit=max_bytes)
        return data, stat.S_IMODE(info.st_mode)&0o777


def write_new(fd,name,data,mode=0o600,replace=False):
    temp='.tmp-'+secrets.token_hex(12)
    handle=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
    try:
        with os.fdopen(handle,'wb') as f:
            f.write(data)
            f.flush()
            os.fchmod(f.fileno(), mode)
            os.fsync(f.fileno())
        if replace:
            os.replace(temp,name,src_dir_fd=fd,dst_dir_fd=fd)
        else:
            os.link(temp,name,src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
            os.unlink(temp,dir_fd=fd)
        os.fsync(fd)
    finally:
        try: os.unlink(temp,dir_fd=fd)
        except FileNotFoundError: pass


def obj(value, allowed, required=()):
    if not isinstance(value,dict) or set(value)-set(allowed) or set(required)-set(value):
        fail('MR_ARGUMENT','Invalid object fields.',allowed=list(allowed),required=list(required))
    return value


def identifier(value):
    if not isinstance(value,str):
        fail('MR_NODE_ID','Node ID must be a string.')
    try: raw=value.encode('utf-8')
    except UnicodeError: raw=b''
    if not 1<=len(raw)<=128 or any(x<32 or x==127 for x in raw):
        fail('MR_NODE_ID','Node ID must have 1 to 128 UTF-8 bytes, without controls.')
    return value


def isolated_native(engine,pin,operation,payload,output_bytes=512*1024):
    from mossrail_bounded_engine import Limits, RunnerError, run_engine
    try:
        return run_engine(engine,pin,operation,scene=payload,
                          limits=Limits(output_bytes=output_bytes))['result']
    except RunnerError as exc:
        raise Fault(exc.code,str(exc),documentation='docs/SEGURANCA-COLABORACAO.md') from exc


def native_resolve(engine,raw,pin=None):
    if pin is not None:
        return isolated_native(engine,pin,'scene-graph-resolve',raw)['nodes']
    with tempfile.TemporaryDirectory(prefix='mossrail-validate-') as folder:
        item=Path(folder)/'scene.json'
        item.write_bytes(raw)
        try:
            p=subprocess.run([str(engine),'scene-graph','resolve',str(item)],stdin=subprocess.DEVNULL,
                             capture_output=True,timeout=10,check=False)
        except FileNotFoundError:
            fail('MR_ENGINE_MISSING','Build the native engine with make or supply --engine.')
        except subprocess.TimeoutExpired:
            fail('MR_ENGINE_TIMEOUT','Native scene validation exceeded ten seconds.')
        if p.returncode:
            fail('MR_SCENE_GRAPH',p.stderr.decode('utf-8',errors='replace').strip()[:500] or 'Native validation failed.',
                 documentation='docs/AGENT-SURFACE.md')
        return decode(p.stdout)['nodes']


def graph(engine,raw,pin=None):
    doc=decode(raw)
    if not isinstance(doc,dict) or type(doc.get('version')) is not int or doc['version']!=1 or not isinstance(doc.get('nodes'),list):
        fail('MR_SCENE_VERSION','Expected a version-1 scene graph object.')
    world=native_resolve(engine,raw,pin)
    ids={n['id'] for n in world}
    visual=doc.get('visual',{})
    if not isinstance(visual,dict):
        fail('MR_SCENE_VISUAL','Visual metadata must be an object.')
    motion=visual.get('motion',{})
    if not isinstance(motion,dict):
        fail('MR_SCENE_VISUAL','Motion metadata must be an object.')
    for location,ref in (('visual.sprites',visual.get('sprites',{})),('visual.motion.tracks',motion.get('tracks',{}))):
        if not isinstance(ref,dict):
            fail('MR_SCENE_VISUAL','Expected a node-keyed object.',field=location)
        if missing:=sorted(set(ref)-ids):
            fail('MR_SCENE_REFERENCE','Visual metadata references a missing node.',field=location,nodes=missing[:12])
    return doc,world


def revision(value):
    if not isinstance(value,str) or not REV.fullmatch(value):
        fail('MR_REVISION','Supply the exact SHA-256 returned by inspect/query.')
    return value


def require_rev(supplied,current):
    if revision(supplied)!=current:
        fail('MR_CONFLICT','The scene changed. Read the current revision before retrying.',current_revision=current)


def transform(value):
    return obj(value,('position','rotation_degrees','scale'))


def changes(doc,ops):
    if not isinstance(ops,list) or not 1<=len(ops)<=256:
        fail('MR_OPERATIONS','Supply between 1 and 256 scene operations.')
    by={n['id']:n for n in doc['nodes']}
    order=list(by)
    visual=doc.get('visual',{})
    sprites=visual.get('sprites',{})
    tracks=visual.get('motion',{}).get('tracks',{})
    for index,op in enumerate(ops):
        try:
            operation=op.get('op') if isinstance(op,dict) else None
            if operation=='add':
                obj(op,('op','id','parent','local'),('id',))
                id=identifier(op['id'])
                if id in by: fail('MR_NODE_EXISTS','This node already exists.',node=id)
                parent=op.get('parent')
                if parent is not None: identifier(parent)
                by[id]={'id':id,'parent':parent,'local':transform(op.get('local',{}))}
                order.append(id)
                continue
            if operation not in ('set_local','set_collider2d','reparent','rename','remove'):
                fail('MR_OPERATION','Unknown scene operation.')
            id=identifier(op.get('id'))
            n=by.get(id)
            if n is None:
                fail('MR_NODE_MISSING','This node does not exist.',node=id)
            if operation=='set_local':
                obj(op,('op','id','local'),('local',))
                n['local']={**n.get('local',{}),**transform(op['local'])}
            elif operation=='set_collider2d':
                obj(op,('op','id','collider'),('collider',))
                collider=op['collider']
                if collider is None:
                    n.pop('collider2d',None)
                else:
                    n['collider2d']=obj(collider,('box','layer','mask'),('box',))
            elif operation=='reparent':
                obj(op,('op','id','parent'),('parent',))
                n['parent']=identifier(op['parent']) if op['parent'] is not None else None
            elif operation=='rename':
                obj(op,('op','id','new_id'),('new_id',))
                rename=identifier(op['new_id'])
                if rename==id: continue
                if rename in by: fail('MR_NODE_EXISTS','The new ID already exists.',node=rename)
                n['id']=rename
                by[rename]=by.pop(id)
                order[order.index(id)]=rename
                for node in by.values():
                    if node.get('parent')==id: node['parent']=rename
                for table in (sprites,tracks):
                    if id in table: table[rename]=table.pop(id)
            else:
                obj(op,('op','id','cascade'),())
                cascade=op.get('cascade',False)
                if type(cascade) is not bool:
                    fail('MR_ARGUMENT','cascade must be a boolean.')
                child={}
                for node in by.values(): child.setdefault(node.get('parent'),[]).append(node['id'])
                if child.get(id) and not cascade:
                    fail('MR_REQUIRE_CASCADE','This node has children; explicitly request cascade to remove its subtree.',node=id)
                removed=set()
                to_visit=[id]
                while to_visit:
                    cur=to_visit.pop()
                    if cur in removed: continue
                    removed.add(cur)
                    to_visit.extend(child.get(cur,[]))
                order=[k for k in order if k not in removed]
                for k in removed:
                    del by[k]; sprites.pop(k,None); tracks.pop(k,None)
        except Fault as e:
            e.data['operation_index']=index
            raise
    doc['nodes']=[by[k] for k in order]
    return doc


def _num(n,lo,hi,name):
    if type(n) is not int or not lo<=n<=hi:
        fail('MR_ARGUMENT',f'{name} must be an integer between {lo} and {hi}.')
    return n


def actor_label(value):
    if (not isinstance(value,str) or not 1<=len(value)<=96 or
        any(unicodedata.category(c) in ('Cc','Cs','Cf') for c in value)):
        fail('MR_ARGUMENT','actor must be a display label of 1–96 characters without controls.')
    return value


class Workspace:
    def __init__(self,path,engine,read_only=False,native_pin=None,native_budget=None):
        if native_budget is not None and native_pin is None:
            fail('MR_BUDGET_CONFIG','A managed native budget requires a trusted engine pin.')
        self._native_budget=native_budget
        self.path=Path(path).resolve(strict=True)
        self.engine=Path(engine).resolve()
        self.read_only=read_only
        self.native_pin=native_pin
        self.root=os.open(self.path,DIR_FLAGS)
        if native_budget is not None:
            try: native_budget.bind_workspace(self.root)
            except BaseException:
                os.close(self.root)
                raise
    def __enter__(self): return self
    def __exit__(self,*args): os.close(self.root)

    @property
    def native_budget(self):
        return self._native_budget

    def _graph(self,raw):
        scope=self._native_budget.native() if self._native_budget is not None else contextlib.nullcontext()
        with scope:
            return graph(self.engine,raw,self.native_pin)

    def _run(self,world,probe):
        from mossrail_physics_preview import run
        scope=self._native_budget.native() if self._native_budget is not None else contextlib.nullcontext()
        with scope:
            return run(self.engine,world,probe,self.native_pin)

    @contextlib.contextmanager
    def file(self,path):
        names=address(path)
        fd=os.dup(self.root)
        try:
            for name in names[:-1]:
                next=nofollow_dir(fd,name)
                os.close(fd);fd=next
            yield fd,names[-1]
        finally:
            os.close(fd)

    def read(self,path,max_bytes=SCENE_LIMIT):
        with self.file(path) as (fd,name):
            return read_at(fd,name,max_bytes,True)

    def scene(self,path):
        raw,_=self.read(path)
        doc,world=self._graph(raw)
        return raw,doc,world

    def inspect(self,path):
        raw,doc,world=self.scene(path)
        visual=doc.get('visual',{})
        return {'schema':1,'path':path,'revision':sha(raw),'nodes':len(world),
                'roots':sum(n['parent'] is None for n in world),'sprites':len(visual.get('sprites',{})),
                'animation_tracks':len(visual.get('motion',{}).get('tracks',{})),
                'camera':visual.get('camera') is not None,'tile_map':visual.get('map') is not None,
                'colliders2d':sum('collider2d_world' in n for n in world)}

    def ecs_plan(self,path,snapshot,expected_revision):
        from mossrail_ecs_plan import operations
        raw,doc,_=self.scene(path)
        require_rev(expected_revision,sha(raw))
        ops=operations(doc,decode(self.read(snapshot)[0]))
        # Apply validates the final native graph and rechecks the revision. It cannot write.
        plan=self.apply(path,expected_revision,ops,dry_run=True) if ops else {
            'schema':1,'dry_run':True,'path':path,'before':expected_revision,'after':expected_revision,
            'changed':False,'operations':0}
        return {**plan,'operation_count':plan['operations'],'operations':ops}

    def query(self,path,contains='',parent=None,roots=False,has=None,fields=None,limit=30,offset=0,expected_revision=None):
        if (not isinstance(contains,str) or len(contains)>128 or type(roots) is not bool or
                has not in ('sprite','motion','collider2d',None) or (roots and parent is not None)):
            fail('MR_ARGUMENT','Invalid scene filters.')
        if parent is not None: identifier(parent)
        limit=_num(limit,1,100,'limit');offset=_num(offset,0,16384,'offset')
        valid_fields=('id','parent','local','world','has_sprite','has_motion','collider2d','collider2d_world')
        if fields is None: fields=['id','parent']
        if (not isinstance(fields,list) or not fields or
            any(not isinstance(x,str) or x not in valid_fields for x in fields) or len(set(fields))!=len(fields)):
            fail('MR_FIELDS','Select unique fields from the allowlist.',allowed=list(valid_fields))
        raw,doc,world=self.scene(path)
        rev=sha(raw)
        if expected_revision is not None: require_rev(expected_revision,rev)
        sprites=doc.get('visual',{}).get('sprites',{})
        tracks=doc.get('visual',{}).get('motion',{}).get('tracks',{})
        def matches(n):
            return (contains.casefold() in n['id'].casefold() and
                    (not roots or n['parent'] is None) and (parent is None or n['parent']==parent) and
                    (has!='sprite' or n['id'] in sprites) and (has!='motion' or n['id'] in tracks) and
                    (has!='collider2d' or 'collider2d_world' in n))
        ids=[i for i,n in enumerate(world) if matches(n)]
        page=[]
        for i in ids[offset:offset+limit]:
            n=world[i]; id=n['id']
            row={**n,'local':doc['nodes'][i].get('local',{}),'has_sprite':id in sprites,'has_motion':id in tracks}
            row['collider2d']=doc['nodes'][i].get('collider2d')
            row.setdefault('collider2d_world',None)
            page.append({key:row[key] for key in fields})
        return {'schema':1,'revision':rev,'total':len(ids),'rows':page,
                'next_offset':offset+limit if offset+limit<len(ids) else None}

    def physics_preview(self,path,expected_revision,probe):
        raw,_,world=self.scene(path)
        rev=sha(raw)
        require_rev(expected_revision,rev)
        return {**self._run(world,probe),'revision':rev,'path':path}

    @contextlib.contextmanager
    def journal(self,path,create):
        address(path)
        with contextlib.ExitStack() as close:
            base=nofollow_dir(self.root,'.mossrail',create);close.callback(os.close,base)
            root=nofollow_dir(base,'scene-journal',create);close.callback(os.close,root)
            folder=nofollow_dir(root,sha(path.encode()),create);close.callback(os.close,folder)
            yield folder

    @contextlib.contextmanager
    def edit_lock(self,folder):
        lock=os.open('lock',os.O_RDWR|os.O_CREAT|os.O_NONBLOCK|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=folder)
        try:
            if not stat.S_ISREG(os.fstat(lock).st_mode):
                fail('MR_PATH','Journal lock is not a regular file.')
            try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError: fail('MR_BUSY','Another Mossrail writer holds this scene lock.')
            yield
        finally:
            os.close(lock)

    def _recover(self,folder,path,current):
        try: record=decode(read_at(folder,'pending.json',16384)[0])
        except FileNotFoundError: return
        if not isinstance(record,dict) or record.get('path')!=path or not TX.fullmatch(str(record.get('transaction',''))):
            fail('MR_JOURNAL','Invalid pending receipt; inspect the local journal.')
        tx=record['transaction']
        receipt='r-'+tx+'.json';snapshot='b-'+tx+'.json'
        try:
            if decode(read_at(folder,receipt,16384)[0])!=record:
                fail('MR_JOURNAL','Pending and committed receipts disagree.')
        except FileNotFoundError:
            if current==record.get('after'):
                old=read_at(folder,snapshot)[0]
                if sha(old)!=record.get('before'): fail('MR_JOURNAL','Recovery snapshot hash does not match the receipt.')
                write_new(folder,receipt,encode(record))
            elif current==record.get('before'):
                try: os.unlink(snapshot,dir_fd=folder)
                except FileNotFoundError: pass
            else:
                fail('MR_RECOVERY_CONFLICT','A pending change conflicts with external edits; no files rewritten.')
        os.unlink('pending.json',dir_fd=folder)
        os.fsync(folder)

    def _commit(self,folder,fd,name,path,before,after,mode,actor,operation_count,reverts=None,before_commit=None):
        records=[n for n in os.listdir(folder) if re.fullmatch(r'b-[0-9]{20}-[a-f0-9]{16}\.json',n)]
        used=sum(os.stat(n,dir_fd=folder,follow_symlinks=False).st_size for n in records)
        if len(records)>=256 or used+len(before)>STATE_LIMIT:
            fail('MR_JOURNAL_LIMIT','Journal retention or byte budget reached. Retain a backup before cleaning it.')
        # Order new receipts monotonically even if the machine clock steps back.
        stamp=max(time.time_ns(),max((int(n[2:22])+1 for n in records),default=0))
        tx=f'{stamp:020d}-'+secrets.token_hex(8)
        record={'schema':1,'transaction':tx,'path':path,'before':sha(before),'after':sha(after),
                'actor':actor,'operations':operation_count,'reverts':reverts}
        if before_commit is not None:
            require_rev(record['before'],sha(read_at(fd,name,private_link=True)[0]))
            before_commit()
        write_new(folder,'pending.json',encode(record))
        write_new(folder,'b-'+tx+'.json',before)
        # Other writers using this gate share a lock. Legacy/external writers do not.
        require_rev(record['before'],sha(read_at(fd,name,private_link=True)[0]))
        write_new(fd,name,after,mode=mode,replace=True)
        write_new(folder,'r-'+tx+'.json',encode(record))
        os.unlink('pending.json',dir_fd=folder); os.fsync(folder)
        return record

    def apply(self,path,expected_revision,operations,actor='local-agent',dry_run=False,_before_commit=None):
        if type(dry_run) is not bool:
            fail('MR_ARGUMENT','dry_run must be a boolean.')
        actor=actor_label(actor)
        if self.read_only and not dry_run: fail('MR_PERMISSION','This session is read-only.')
        def plan(current):
            require_rev(expected_revision,sha(current))
            doc,_=self._graph(current)
            previous=encode(doc)
            changed=encode(changes(doc,operations))
            if changed==previous: return current
            if len(changed)>SCENE_LIMIT: fail('MR_LIMIT','Proposed scene exceeds 8 MiB.')
            self._graph(changed)
            return changed
        if dry_run:
            raw,_=self.read(path);after=plan(raw)
            return {'schema':1,'dry_run':True,'path':path,'before':sha(raw),'after':sha(after),
                    'changed':raw!=after,'operations':len(operations)}
        with self.file(path) as (fd,name):
            read_at(fd,name,private_link=True) # Reject a missing or symlinked scene before journal creation.
            with self.journal(path,True) as journal, self.edit_lock(journal):
                raw,mode=read_at(fd,name,private_link=True)
                self._recover(journal,path,sha(raw))
                after=plan(raw)
                if raw==after:
                    return {'schema':1,'path':path,'changed':False,'revision':sha(raw)}
                return self._commit(journal,fd,name,path,raw,after,mode,actor,len(operations),before_commit=_before_commit)

    def history(self,path,limit=20,offset=0):
        limit=_num(limit,1,100,'limit');offset=_num(offset,0,256,'offset')
        try:
            with self.journal(path,False) as folder:
                names=sorted((v for v in os.listdir(folder) if re.fullmatch(r'r-[0-9]{20}-[a-f0-9]{16}\.json',v)),reverse=True)
                rows=[decode(read_at(folder,item,16384)[0]) for item in names[offset:offset+limit]]
                pending='pending.json' in os.listdir(folder)
        except FileNotFoundError:
            return {'schema':1,'total':0,'rows':[],'pending':False,'next_offset':None}
        return {'schema':1,'total':len(names),'rows':rows,'pending':pending,
                'next_offset':offset+limit if offset+limit<len(names) else None}

    @contextlib.contextmanager
    def read_journal(self,path):
        with self.journal(path,False) as folder:
            try:lock=os.open('lock',READ_FLAGS,dir_fd=folder)
            except FileNotFoundError:fail('MR_JOURNAL','Journal exists but has no lock file.')
            try:
                if not stat.S_ISREG(os.fstat(lock).st_mode):
                    fail('MR_PATH','Journal lock is not a regular file.')
                try:fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
                except BlockingIOError:fail('MR_BUSY','A writer currently holds the journal lock.')
                yield folder
            finally:
                os.close(lock)

    def audit(self,path,expected_revision,limit=20,offset=0):
        from mossrail_scene_audit import journal_rows
        limit=_num(limit,1,100,'limit');offset=_num(offset,0,256,'offset')
        current=sha(self.read(path)[0])
        require_rev(expected_revision,current)
        pending=False
        try:
            with self.read_journal(path) as folder:
                receipts,gaps,used=journal_rows(folder,path,True)
                pending='pending.json' in os.listdir(folder)
        except FileNotFoundError:
            receipts,gaps,used=[],[],0
        require_rev(current,sha(self.read(path)[0]))
        tip=receipts[-1]['after'] if receipts else None
        return {'schema':1,'path':path,'revision':current,'tip_revision':tip,'pending':pending,
                'tip_matches':current==tip if tip is not None else None,'snapshots_verified':len(receipts),
                'continuity_gaps':gaps[offset:offset+limit],'continuity_gap_count':len(gaps),
                'next_offset':offset+limit if offset+limit<len(gaps) else None,'snapshot_bytes':used}

    def watch(self,path,after_revision,timeout_ms=1500):
        # Short, synchronous polls: portable across CLI/RPC/MCP without a
        # daemon, no inotify watch quota and no push messages interleaved
        # with JSON-RPC responses. Atomic replacements are seen by name.
        prior=revision(after_revision)
        timeout_ms=_num(timeout_ms,0,5000,'timeout_ms')
        deadline=time.monotonic()+timeout_ms/1000
        while True:
            try:
                with self.file(path) as (fd,name):
                    current=sha(read_at(fd,name,SCENE_LIMIT,True,watch=True)[0])
            except Fault as exc:
                # Atomic replacement can unlink an opened inode before fstat.
                # Retry only that transient observation, never accept hard links.
                remaining=deadline-time.monotonic()
                if exc.data['code']!='MR_WATCH_REPLACED' or remaining<=0:
                    raise
                time.sleep(min(.005,remaining))
                continue
            if current!=prior:
                return {'schema':1,'path':path,'after_revision':prior,'revision':current,'changed':True}
            remaining=deadline-time.monotonic()
            if remaining<=0:
                return {'schema':1,'path':path,'after_revision':prior,'revision':current,'changed':False}
            time.sleep(min(.25,remaining))

    def diff(self,path,base_revision,expected_revision,contains='',kind=None,fields=None,limit=30,offset=0):
        from mossrail_scene_audit import diff, journal_rows, projection, verified_snapshot
        base_revision=revision(base_revision)
        limit=_num(limit,1,100,'limit');offset=_num(offset,0,32768,'offset')
        all_fields=('parent','local','world','collider2d','collider2d_world','sprite_digest','track_digest','other_digest')
        if fields is None: fields=list(all_fields)
        if (not isinstance(contains,str) or len(contains)>128 or kind not in (None,'added','removed','changed') or
            not isinstance(fields,list) or not fields or any(k not in all_fields for k in fields) or
            len(set(fields))!=len(fields)):
            fail('MR_ARGUMENT','Invalid scene diff filters.')
        current=head=self.read(path)[0]
        require_rev(expected_revision,sha(current))
        tip_matches=None
        if base_revision==expected_revision:
            base=head
        else:
            try:
                with self.read_journal(path) as folder:
                    if 'pending.json' in os.listdir(folder):
                        fail('MR_JOURNAL_PENDING','Repair the pending receipt with an authorized writer before comparing.')
                    receipts,_,_=journal_rows(folder,path,False)
                    tip_matches=receipts[-1]['after']==expected_revision if receipts else None
                    snapshot=next((row for row in reversed(receipts) if row['before']==base_revision),None)
                    if snapshot is None:
                        fail('MR_REVISION_NOT_RETAINED','Base revision is not retained in this scene journal.')
                    base=verified_snapshot(folder,snapshot)
            except FileNotFoundError:
                fail('MR_REVISION_NOT_RETAINED','Base revision is not retained in this scene journal.')
        previous=projection(*self._graph(base))
        current_projected=previous if base==head else projection(*self._graph(head))
        require_rev(expected_revision,sha(self.read(path)[0]))
        report=diff(previous,current_projected,kind,contains,fields,limit,offset)
        out={'schema':1,'path':path,'base_revision':base_revision,'revision':expected_revision,
             'journal_tip_matches':tip_matches,'byte_identical':base==head,**report}
        if len(encode(out))>RPC_LIMIT//3:fail('MR_LIMIT','Select fewer diff rows or fields.')
        return out

    def revert(self,path,transaction,expected_revision,actor='local-agent',_before_commit=None):
        actor=actor_label(actor)
        if self.read_only: fail('MR_PERMISSION','This session is read-only.')
        if not isinstance(transaction,str) or not TX.fullmatch(transaction):
            fail('MR_TRANSACTION','Invalid transaction ID.')
        with self.file(path) as (fd,name),self.journal(path,False) as journal,self.edit_lock(journal):
            current,mode=read_at(fd,name,private_link=True);rev=sha(current)
            self._recover(journal,path,rev)
            require_rev(expected_revision,rev)
            record=decode(read_at(journal,'r-'+transaction+'.json',16384)[0])
            if record.get('path')!=path or record.get('transaction')!=transaction or record.get('after')!=rev:
                fail('MR_REVERT_CONFLICT','Revert only applies while the exact result of that transaction is current.')
            before=read_at(journal,'b-'+transaction+'.json')[0]
            if sha(before)!=record.get('before'): fail('MR_JOURNAL','Snapshot hash does not match the receipt.')
            self._graph(before)
            return self._commit(journal,fd,name,path,current,before,mode,actor,0,transaction,before_commit=_before_commit)
