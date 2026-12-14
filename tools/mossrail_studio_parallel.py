"""Local transaction queue for parallel scene and content-addressed asset reviews."""
import argparse
from copy import deepcopy
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from mossrail_document import encode, decode, sha

SLUG=re.compile(r'[a-z][a-z0-9_-]{0,63}\Z')
HEX=re.compile(r'[a-f0-9]{64}\Z')
LIMIT=2*1024*1024
SCHEMA='mossrail.production-parallel/v1'
class Rejected(ValueError):pass
def check(v,why):
    if not v:raise Rejected(why)
def ident(v):return type(v) is str and SLUG.fullmatch(v)
def exact(v,k):return type(v) is dict and set(v)==set(k)
def digest(v):return sha(encode(v))
def path(v):
    check(type(v) is str and 2<=len(v.split('.'))<=6 and all(ident(k) for k in v.split('.')),
          'Invalid semantic selector.')
    return v.split('.')
def hit(a,b):return a==b or a.startswith(b+'.') or b.startswith(a+'.')
def locate(doc,k):
    keys=path(k);obj=doc
    for x in keys[:-1]:
        check(type(obj) is dict and x in obj,'Missing selector parent.')
        obj=obj[x]
    check(type(obj) is dict and keys[-1] in obj,'Selector must already exist.')
    return obj,keys[-1]
def get(doc,k):
    obj,n=locate(doc,k);return obj[n]
def set_at(doc,k,val):
    obj,n=locate(doc,k);obj[n]=val
def changes(doc,updates,selectors):
    check(type(updates) is dict and set(updates)==set(selectors),'Patch must match contracted selectors.')
    for k,v in updates.items():
        old=get(doc,k)
        check(type(v) is type(old) and type(v) in (str,int,bool),
              'Only type-stable leaf patches are accepted.')
        if k.startswith('assets.'):
            check(type(v) is str and HEX.fullmatch(v),'Asset descriptors must pin a content SHA-256.')
    return updates
def init(d):
    check(exact(d,('bible','budget','resources','tasks')) and exact(d['bible'],('version','rules'))
          and type(d['bible']['version']) is int and d['bible']['version']>=1 and bool(d['bible']['rules']),
          'Upload a versioned production bible.')
    budget=d['budget'];check(type(budget) is int and 1<=budget<=64,'Invalid worker budget.')
    check(type(d['resources']) is dict and type(d['tasks']) is list and 1<=len(d['tasks'])<=48,
          'Invalid production resources or contracts.')
    tasks={}
    for t in d['tasks']:
        check(exact(t,('id','owner','reviewer','branch','selectors','dependencies','cost'))
             and all(ident(t[i]) for i in ('id','owner','reviewer','branch'))
             and t['id'] not in tasks and t['owner']!=t['reviewer'] and all(t['branch']!=v['branch'] for v in tasks.values())
             and type(t['cost']) is int and 1<=t['cost']<=budget,'Bad or repeated contract.')
        ss=t['selectors'];deps=t['dependencies']
        check(type(ss) is list and 1<=len(ss)<=12 and type(deps) is list and all(ident(x) for x in deps),
              'Bad selector/dependency list.')
        for i,k in enumerate(ss):
            get(d['resources'],k);check(not any(hit(k,j) for j in ss[:i]),'Overlapping selectors in one contract.')
        changes(d['resources'],{k:get(d['resources'],k) for k in ss},ss)
        tasks[t['id']]={**t,'phase':'queued','base':{k:get(d['resources'],k) for k in ss},'base_head':digest(d['resources'])}
    ordered=set()
    while len(ordered)<len(tasks):
        nxt={i for i,t in tasks.items() if i not in ordered and set(t['dependencies'])<=ordered}
        check(nxt,'Dependency graph has missing task or cycle.');ordered|=nxt
    return {'schema':SCHEMA,'bible':deepcopy(d['bible']),'bible_sha256':digest(d['bible']),
            'budget':budget,'resources':deepcopy(d['resources']),'queue':list(tasks),'tasks':tasks,'events':[],
            'snapshots':{digest(d['resources']):deepcopy(d['resources'])}}
def viewed(s):
    active=[t for t in s['tasks'].values() if t['phase'] in ('running','in_review')]
    return {'head':digest(s['resources']),'budget_used':sum(t['cost'] for t in active),
            'locks':{k:t['branch'] for t in active for k in t['selectors']}}
def step(s,d):
    action=d.get('action');i=d.get('task');actor=d.get('actor')
    check(ident(i) and i in s['tasks'] and ident(actor),'Unknown contract or actor.')
    t=s['tasks'][i];now=s['resources'];view=viewed(s);result={}
    if action=='claim':
        check(exact(d,('action','task','actor')) and actor==t['owner'] and t['phase']=='queued','Claim denied.')
        check(all(s['tasks'][j]['phase']=='merged' for j in t['dependencies']),'Dependency not merged.')
        check(not any(hit(k,l) for k in t['selectors'] for l in view['locks']),'Selective lock busy.')
        check(view['budget_used']+t['cost']<=s['budget'],'Resource budget exhausted.')
        t['phase']='running'
    elif action=='submit':
        check(exact(d,('action','task','actor','patch')) and actor==t['owner'] and t['phase']=='running','Submission denied.')
        t['proposal']=changes(now,d['patch'],t['selectors']);t['phase']='in_review'
    elif action=='review':
        check(exact(d,('action','task','actor','comment')) and actor==t['reviewer'] and t['phase']=='in_review'
              and type(d['comment']) is str and 4<=len(d['comment'])<=512,'Cross-review denied.')
        new=t['proposal']
        errors=[k for k,v in new.items() if get(now,k)!=t['base'][k] and get(now,k)!=v]
        t['review']={'actor':actor,'comment':d['comment'],'proposal_sha256':digest(new),'conflicts':errors}
        if errors:t['phase']='conflict';result={'conflicts':errors}
        else:
            t['undo']={k:get(now,k) for k,v in new.items() if get(now,k)!=v}
            for k,v in new.items():set_at(now,k,v)
            t['phase']='merged';t['merged_head']=digest(now)
    elif action=='rebase':
        check(exact(d,('action','task','actor')) and actor==t['owner'] and t['phase']=='conflict','Rebase denied.')
        t['base']={k:get(now,k) for k in t['selectors']};t['base_head']=digest(now);t['phase']='queued'
    elif action=='abandon':
        check(exact(d,('action','task','actor')) and actor in (t['owner'],t['reviewer'])
              and t['phase'] in ('running','in_review','conflict'),'Abandon denied.')
        t['phase']='abandoned'
    elif action=='restore':
        check(exact(d,('action','task','actor','expect_head','comment')) and actor==t['reviewer']
              and t['phase']=='merged' and d['expect_head']==view['head'] and type(d['comment']) is str
              and 4<=len(d['comment'])<=512,'Restore denied or head changed.')
        check(not any(i in x['dependencies'] and x['phase'] in ('running','in_review','merged')
                      for x in s['tasks'].values()),'A live or merged dependent needs this revision.')
        check(all(get(now,k)==t['proposal'][k] and not any(hit(k,l) for l in view['locks']) for k in t['undo']),
              'Restore would overwrite newer work or an active lock.')
        for k,v in t['undo'].items():set_at(now,k,v)
        t['phase']='restored';t['restore_comment']=d['comment']
    else:raise Rejected('Unknown operation.')
    s['snapshots'].setdefault(digest(now),deepcopy(now))
    check(len(s['events'])<384,'Journal full; archive this production run.')
    s['events'].append({'action':action,'task':i,'actor_label':actor,'branch':t['branch'],'before':view['head'],
                        'after':digest(now),'phase':t['phase'],'input_sha256':digest(d)})
    return {**result,'phase':t['phase'],**viewed(s)}
def read_at(folder,name):
    fd=os.open(folder/name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        info=os.fstat(f.fileno());check(stat.S_ISREG(info.st_mode) and info.st_nlink==1,'Not a private regular state file.')
        b=f.read(LIMIT+1);check(len(b)<=LIMIT,'State exceeds limit.')
        return decode(b)
def transaction(folder,request):
    check(folder.is_dir() and folder.resolve()==folder.absolute(),'Use an existing canonical private state directory.')
    fd=os.open(folder/'production.lock',os.O_CREAT|os.O_NOFOLLOW|os.O_RDWR|os.O_NONBLOCK,0o600)
    with os.fdopen(fd,'rb') as lock:
        info=os.fstat(lock.fileno());check(stat.S_ISREG(info.st_mode) and info.st_nlink==1,'Invalid journal lock.')
        fcntl.flock(lock,fcntl.LOCK_EX)
        try:s=read_at(folder,'production.json')
        except FileNotFoundError:s=None
        if request.get('action')=='init':
            check(s is None and exact(request,('action','plan')),'State already exists or malformed init.')
            s=init(request['plan']);r=viewed(s)
        else:
            check(type(s) is dict and s.get('schema')==SCHEMA and s.get('bible_sha256')==digest(s['bible']),
                  'No valid production state.')
            if request=={'action':'inspect'}:return {**viewed(s),'state':s}
            if exact(request,('action','head')) and request['action']=='snapshot':
                snap=s['snapshots'].get(request['head'])
                check(snap is not None and digest(snap)==request['head'],'Unknown or invalid snapshot pin.')
                return {'head':request['head'],'snapshot':snap}
            r=step(s,request)
        data=encode(s);check(len(data)<=LIMIT,'State exceeds budget.')
        with tempfile.NamedTemporaryFile(dir=folder,delete=False) as f:
            dest=f.name
            try:
                f.write(data);f.flush();os.fsync(f.fileno())
                os.replace(dest,folder/'production.json')
                directory=os.open(folder,os.O_DIRECTORY)
                try:os.fsync(directory)
                finally:os.close(directory)
            finally:
                if os.path.exists(dest):os.unlink(dest)
        return r
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--state-dir',type=Path,required=True);a=p.parse_args()
    try:
        b=sys.stdin.buffer.read(LIMIT+1);check(len(b)<=LIMIT,'Request exceeds limit.')
        d=decode(b);check(type(d) is dict,'Expected an object.')
        print(encode(transaction(a.state_dir,d)).decode(),end='')
    except (ValueError,OSError,KeyError,TypeError) as e:
        p.exit(2,json.dumps({'code':'MR_STUDIO_PARALLEL_REJECTED','message':str(e)})+'\n')
if __name__=='__main__':main()
