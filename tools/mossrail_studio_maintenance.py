"""Local versioned content releases with declarative mods and atomic rollback."""
import argparse
from copy import deepcopy
from pathlib import Path
import fcntl
import os
import re
import stat
import sys
from mossrail_document import decode, encode, Fault, sha, write_new
from mossrail_save_model import state as migrate_save

SCHEMA='mossrail.maintenance-state/v1'
MAX=4*1024*1024
NAME=re.compile(r'[a-z][a-z0-9-]{0,48}\Z')
SHA=re.compile(r'[a-f0-9]{64}\Z')
PROFILES={'fog':(0,255),'ink':(0,31),'background':(0,31)}
APIS={'release_api':1,'patch_schema':1,'mod_schema':1,'dlc_schema':1,'save_input_versions':[1,2],
      'save_output_version':2,'deprecations':[{'surface':'save.profile.options','deprecated_in_release':2,
            'replacement':'save.profile.preferences','policy':'read and migrate v1; do not write version 1 after upgrade'}],
      'mods_are_data_only':True}

def need(v,msg):
    if not v:raise ValueError(msg)
def exact(row,keys):return type(row) is dict and set(row)==set(keys)
def ident(v):return type(v) is str and NAME.fullmatch(v)
def pin(v):return type(v) is str and SHA.fullmatch(v)
def hashdoc(v):return sha(encode(v))
def bounded(fd,name,optional=False):
    try:f=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
    except FileNotFoundError:
        if optional:return None
        raise
    with os.fdopen(f,'rb') as s:
        info=os.fstat(s.fileno());need(stat.S_ISREG(info.st_mode) and info.st_nlink==1,'Unsafe capsule file.')
        b=s.read(MAX+1);need(len(b)<=MAX,'Capsule byte budget exceeded.')
        return decode(b)
def tag(k,v):
    need(k in PROFILES and type(v) is int and PROFILES[k][0]<=v<=PROFILES[k][1],
         'Unrecognized or out-of-range presentation setting.')
    return v
def rulemap(d):
    need(type(d) is dict and 1<=len(d)<=len(PROFILES),'Expected a nonempty approved settings map.')
    return {k:tag(k,v) for k,v in d.items()}
def checked_release(v):
    need(exact(v,('version','project_pin','settings','content','mods','save'))
         and type(v['version']) is int and 1<=v['version']<=1000 and pin(v['project_pin'])
         and type(v['content']) is dict and type(v['mods']) is dict,'Bad release snapshot.')
    rulemap(v['settings']);migrate_save(v['save'])
    need(v['save']['version']==(1 if v['version']==1 else 2),'Save schema mismatches release policy.')
    occupied=set()
    for k,m in v['mods'].items():
        need(ident(k) and exact(m,('api','id','rules')) and m['api']==1 and m['id']==k,'Unsupported mod schema.')
        overrides=rulemap(m['rules'])
        need(not occupied.intersection(overrides),'Mods may not override the same setting.')
        occupied.update(overrides)
    for k,d in v['content'].items():checked_dlc(k,d,v['version'])
    return v
def checked_dlc(k,d,version):
    need(ident(k) and exact(d,('api','id','requires_release','asset_sha256','localization'))
         and d['api']==1 and d['id']==k and type(d['requires_release']) is int and 2<=d['requires_release']<=version
         and pin(d['asset_sha256']) and exact(d['localization'],('en','pt-BR'))
         and all(type(x) is str and 3<=len(x)<=240 and x.isprintable() for x in d['localization'].values()),
         'Invalid DLC dependency, field, or pinned asset.')
def effective(v):
    base=dict(v['settings'])
    for m in sorted(v['mods']):base.update(v['mods'][m]['rules'])
    return base
def change(active,patch,blobs):
    need(exact(patch,('api','from_version','to_version','from_sha256','set','add_dlc','save_target')) and patch['api']==1
         and type(patch['from_version']) is int and patch['from_version']==active['version']
         and type(patch['to_version']) is int and patch['to_version']==active['version']+1
         and patch['from_sha256']==hashdoc(active) and patch['save_target']==2,'Patch base, API, or save schema differs.')
    need(type(patch['add_dlc']) is list and len(patch['add_dlc'])<=8 and type(blobs) is dict,'Invalid DLC batch.')
    new=deepcopy(active);new['version']=patch['to_version'];new['settings'].update(rulemap(patch['set']))
    new['save']=migrate_save(active['save'])
    used=set()
    for d in patch['add_dlc']:
        need(type(d) is dict and ident(d.get('id')) and d['id'] not in new['content'],'DLC ID already exists.')
        checked_dlc(d['id'],d,new['version'])
        k=d['asset_sha256'];txt=blobs.get(k)
        need(type(txt) is str and 3<=len(txt)<=65536 and sha(txt.encode())==k,'DLC payload hash mismatch.')
        used.add(k);new['content'][d['id']]=d
    need(used==set(blobs),'Undeclared DLC content supplied.')
    return checked_release(new)
def summarize(s):
    v=s['active'];return {'revision':hashdoc(v),'release':v['version'],'save_version':v['save']['version'],
                          'effective_settings':effective(v),'mod_ids':sorted(v['mods']),'dlc_ids':sorted(v['content']),
                          'previous_revision':None if not s['previous'] else hashdoc(s['previous'])}
def load_game(fd):
    s=bounded(fd,'release.json')
    need(exact(s,('schema','active','active_sha256','previous','previous_sha256','assets','sequence')) and s['schema']==SCHEMA,
         'No verified release capsule.')
    for key in ('active','previous'):
        v=s[key]
        need(s[key+'_sha256']==(None if v is None else hashdoc(checked_release(v))),'Capsule snapshot hash changed.')
        if v:
            for d in v['content'].values():
                t=s['assets'].get(d['asset_sha256'])
                need(type(t) is str and sha(t.encode())==d['asset_sha256'],'Stored DLC bytes failed verification.')
    return s
def saved(fd,s):
    b=encode(s);need(len(b)<=MAX,'Release capsule exceeds size budget.')
    write_new(fd,'release.json',b,replace=True)
def command(fd,d,interrupt):
    op=d.get('action')
    if op=='init':
        need(exact(d,('action','release')) and bounded(fd,'release.json',True) is None,'Release capsule already exists.')
        v=checked_release(d['release'])
        need(v['version']==1 and not v['content'],'Initialize only an unmodified legacy release.')
        s={'schema':SCHEMA,'active':v,'active_sha256':hashdoc(v),'previous':None,'previous_sha256':None,
           'assets':{},'sequence':0}
        saved(fd,s);return summarize(s)
    s=load_game(fd);active=s['active']
    if op=='inspect':return {**summarize(s),'stage_pending':bounded(fd,'pending.json',True) is not None,
                             'save':active['save'],'content':active['content'],'sequence':s['sequence']}
    if op=='project':
        need(exact(d,('action','source')) and type(d['source']) is dict
             and hashdoc(d['source'])==active['project_pin'],'Project source pin does not match this release.')
        return {'project':{**d['source'],**effective(active)},'release_revision':s['active_sha256']}
    if op=='content':
        need(exact(d,('action','id','locale')) and ident(d['id']) and d['id'] in active['content']
             and d['locale'] in ('en','pt-BR'),'DLC is not installed or locale is unsupported.')
        desc=active['content'][d['id']]
        return {'content':desc['id'],'locale':d['locale'],'label':desc['localization'][d['locale']],
                'payload_sha256':desc['asset_sha256'],'payload':s['assets'][desc['asset_sha256']]}
    pending=bounded(fd,'pending.json',True)
    if op=='recover':
        need(pending is not None and pending['from'] in (s['active_sha256'],s['previous_sha256'])
             and (pending['from']==s['active_sha256'] or pending['to']==s['active_sha256']),'No recoverable update stage.')
        os.unlink('pending.json',dir_fd=fd);os.fsync(fd);return {**summarize(s),'discarded_staged_update':True}
    need(pending is None,'Incomplete stage found; recover before more writes.')
    if op=='patch':
        need(exact(d,('action','patch','blobs')),'Invalid patch envelope.')
        nxt=change(active,d['patch'],d['blobs'])
        pins={**s['assets'],**d['blobs']}
    elif op=='rollback':
        need(exact(d,('action','expect_sha256')) and s['previous'] is not None and d['expect_sha256']==s['active_sha256'],
             'Rollback requires the current pinned release.')
        nxt=deepcopy(s['previous']);pins=s['assets']
    else:raise ValueError('Unknown maintenance operation.')
    new={**s,'active':nxt,'active_sha256':hashdoc(nxt),'previous':active,'previous_sha256':hashdoc(active),
         'assets':pins,'sequence':s['sequence']+1}
    # Keep only assets reachable from the two retained snapshots.
    refs={c['asset_sha256'] for v in (active,nxt) for c in v['content'].values()}
    new['assets']={k:val for k,val in pins.items() if k in refs}
    need(len(encode(new))<=MAX,'Release capsule exceeds size budget.')
    write_new(fd,'pending.json',encode({'from':s['active_sha256'],'to':new['active_sha256']}))
    if interrupt:os._exit(75)  # isolated local acceptance witness, before commit
    saved(fd,new)
    os.unlink('pending.json',dir_fd=fd);os.fsync(fd)
    return summarize(new)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--state-dir',type=Path)
    p.add_argument('--capabilities',action='store_true');p.add_argument('--simulate-interruption',action='store_true');a=p.parse_args()
    if a.capabilities:sys.stdout.buffer.write(encode(APIS));return 0
    try:
        need(a.state_dir is not None and a.state_dir.is_dir() and a.state_dir.resolve()==a.state_dir.absolute(),
             'Use a private canonical existing state directory.')
        b=sys.stdin.buffer.read(MAX+1);need(len(b)<=MAX,'Request exceeds byte budget.');d=decode(b);need(type(d) is dict,'Invalid request.')
        need(not a.simulate_interruption or d.get('action')=='patch','Interruption fixture is for patches only.')
        fd=os.open(a.state_dir,os.O_DIRECTORY|os.O_NOFOLLOW|os.O_RDONLY)
        try:
            l=os.open('release.lock',os.O_CREAT|os.O_NOFOLLOW|os.O_RDWR|os.O_NONBLOCK,0o600,dir_fd=fd)
            with os.fdopen(l,'rb') as f:
                info=os.fstat(f.fileno());need(stat.S_ISREG(info.st_mode) and info.st_nlink==1,'Unsafe release lock.')
                fcntl.flock(f,fcntl.LOCK_EX)
                r=command(fd,d,a.simulate_interruption)
        finally:os.close(fd)
        sys.stdout.buffer.write(encode(r));return 0
    except (Fault,ValueError,OSError,TypeError,KeyError) as e:
        p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
