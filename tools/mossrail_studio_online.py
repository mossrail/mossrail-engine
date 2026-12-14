"""Private dedicated operations worker with inherited socket, scoped roles and local recovery."""
import argparse
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hmac
import os
import re
import socket
import stat
import sys
from mossrail_document import decode,encode,sha,write_new

MAX=128*1024
SLUG=re.compile(r'[a-z][a-z0-9-]{0,47}\Z')
HEX=re.compile(r'[a-f0-9]{64}\Z')
ROLES={'player','ops','moderator','support'}
CATEGORIES={'connection','save','billing','accessibility'}
STORE_REQUIREMENTS={'steam-draft':('depot_candidate','rollback_candidate','localized_copy'),
                    'itch-draft':('package_candidate','channel_name','localized_copy')}
GRANTS={'health':ROLES,'session':{'player'},'consent':{'player'},'metric':{'player'},'ticket':{'player'},
        'ticket-status':{'player'},'ticket-close':{'support'},'moderate':{'moderator'},'audit':{'ops'},
        'rollout':{'ops'},'rollback':{'ops'},'backup':{'ops'},'restore':{'ops'},'incident':{'ops'},
        'store-preview':{'ops'}}
SCHEMA='mossrail.online-operations/v1'
class Denied(ValueError):
    def __init__(self,code):self.code=code
def watch(cond,code):
    if not cond:raise Denied(code)
def ident(x):return type(x) is str and SLUG.fullmatch(x)
def fingerprint(x):return type(x) is str and HEX.fullmatch(x)
def exact(d,kk):return type(d) is dict and d.keys()==set(kk)
def int_range(x,l,h):return type(x) is int and l<=x<=h
def digest(x):return sha(encode(x))
def read_regular(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        st=os.fstat(f.fileno())
        watch(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_mode&0o077==0,'private-file-required')
        raw=f.read(MAX+1);watch(len(raw)<=MAX,'byte-budget')
        return decode(raw)
def roles(path):
    raw=read_regular(path)
    watch(type(raw) is list and 1<=len(raw)<=64,'credentials-format')
    out={}
    for x in raw:
        watch(exact(x,('token_sha256','player','role')) and fingerprint(x['token_sha256'])
              and x['role'] in ROLES and ident(x['player']) and x['token_sha256'] not in out,'credentials-format')
        out[x['token_sha256']]=(x['player'],x['role'])
    return out
def init():
    return {'schema':SCHEMA,'release':{'stable':'r1','candidate':None,'percent':0,'previous':None},
            'consent':{},'counts':{},'moderation':{},'tickets':{},'incidents':[],'audit':[]}
def verify_state(d):
    watch(exact(d,('schema','release','consent','counts','moderation','tickets','incidents','audit'))
          and d['schema']==SCHEMA,'state-format')
    r=d['release'];watch(exact(r,('stable','candidate','percent','previous')) and ident(r['stable'])
                         and all(r[k] is None or ident(r[k]) for k in ('candidate','previous'))
                         and int_range(r['percent'],0,99),'release-format')
    for k in ('consent','counts','moderation','tickets'):watch(type(d[k]) is dict and len(d[k])<=256,'state-budget')
    for k in ('incidents','audit'):watch(type(d[k]) is list and len(d[k])<=256,'journal-budget')
    watch(all(ident(k) and type(v) is bool for k,v in d['consent'].items()),'consent-format')
    watch(all(ident(k) and int_range(v,0,1_000_000) for k,v in d['counts'].items()),'metric-format')
    watch(all(ident(k) and v in ('restricted','restored') for k,v in d['moderation'].items()),'moderation-format')
    watch(all(fingerprint(k) and exact(t,('owner','category','status')) and ident(t['owner'])
              and t['category'] in CATEGORIES and t['status'] in ('open','closed') for k,t in d['tickets'].items()),
          'ticket-format')
    for e in d['incidents']:
        watch(exact(e,('tag','phase')) and ident(e['tag']) and e['phase'] in ('open','resolved'),'incident-format')
    for e in d['audit']:
        watch(exact(e,('operation','role','result')) and e['operation'] in GRANTS and e['role'] in ROLES
              and e['result']=='accepted','audit-format')
    return d
def authenticate(token,grants):
    watch(type(token) is str and 32<=len(token)<=256 and token.isascii(),'denied')
    candidate=sha(token.encode());match=None
    for pin,user in grants.items():
        if hmac.compare_digest(candidate,pin):match=user
    watch(match is not None,'denied')
    return match
def fields(x,ss):watch(exact(x,ss),'bad-arguments')
def action(s,who,role,op,a):
    r=s['release'];mut=True
    if op=='health':
        fields(a,());mut=False;out={'service':'ready','protocol':1,'release':r['stable']}
    elif op=='session':
        fields(a,());mut=False
        watch(s['moderation'].get(who)!='restricted','player-restricted')
        bucket=int(sha((who+':'+str(r['candidate'])).encode())[:8],16)%100
        out={'player':who,'release':r['candidate'] if r['candidate'] and bucket<r['percent'] else r['stable'],
             'telemetry_consent':s['consent'].get(who,False)}
    elif op=='consent':
        fields(a,('enabled',));watch(type(a['enabled']) is bool,'consent-format')
        s['consent'][who]=a['enabled'];out={'enabled':a['enabled']}
    elif op=='metric':
        fields(a,('event',));watch(s['consent'].get(who) is True,'no-consent')
        watch(a['event'] in ('connected','completed'),'invalid-metric')
        s['counts'][a['event']]=s['counts'].get(a['event'],0)+1;out={'recorded':True}
    elif op=='ticket':
        fields(a,('category','nonce'));watch(a['category'] in CATEGORIES and ident(a['nonce']),'ticket-format')
        t=sha((who+':'+a['nonce']).encode())
        watch(t not in s['tickets'],'ticket-exists')
        s['tickets'][t]={'owner':who,'category':a['category'],'status':'open'};out={'id':t,'status':'open'}
    elif op in ('ticket-status','ticket-close'):
        fields(a,('id',));watch(fingerprint(a['id']),'ticket-unavailable')
        t=s['tickets'].get(a['id'])
        watch(t and (op=='ticket-close' or t['owner']==who),'ticket-unavailable')
        mut=(op=='ticket-close');t['status']='closed' if mut else t['status']
        out={'id':a['id'],'category':t['category'],'status':t['status']}
    elif op=='moderate':
        fields(a,('player','mode'));watch(ident(a['player']) and a['mode'] in ('restricted','restored'),'bad-arguments')
        s['moderation'][a['player']]=a['mode'];out={'mode':a['mode']}
    elif op=='audit':
        fields(a,());mut=False
        out={'release':r['stable'],'candidate':r['candidate'],'rollout_percent':r['percent'],
             'counts':s['counts'],'operations':dict(Counter(e['operation'] for e in s['audit'])),
             'incidents':s['incidents']}
    elif op=='rollout':
        fields(a,('candidate','percent'));watch(ident(a['candidate']) and a['candidate']!=r['stable']
                 and int_range(a['percent'],0,100),'release-format')
        if a['percent']==100:
            r.update(stable=a['candidate'],previous=r['stable'],candidate=None,percent=0)
        else:r.update(candidate=a['candidate'],percent=a['percent'])
        out=deepcopy(r)
    elif op=='rollback':
        fields(a,('expected',));watch(r['stable']==a['expected'] and (r['candidate'] or r['previous']),'release-conflict')
        if r['candidate']:r.update(candidate=None,percent=0)
        else:r.update(stable=r['previous'],previous=None,percent=0)
        out=deepcopy(r)
    elif op=='backup':
        fields(a,());mut=False
        out={'snapshot':deepcopy(s),'sha256':digest(s),'private':True,'authentication_material_included':False}
    elif op=='restore':
        fields(a,('snapshot','sha256','expect_current'));watch(digest(s)==a['expect_current']
               and fingerprint(a['sha256']) and digest(a['snapshot'])==a['sha256'],'restore-conflict')
        restored=verify_state(deepcopy(a['snapshot']));s.clear();s.update(restored)
        out={'restored':True,'stable_release':s['release']['stable'],'snapshot_sha256':a['sha256']}
    elif op=='incident':
        fields(a,('tag','phase'));watch(ident(a['tag']) and a['phase'] in ('open','resolved'),'incident-format')
        s['incidents']=(s['incidents']+[{'tag':a['tag'],'phase':a['phase']}])[-64:];out={'phase':a['phase']}
    elif op=='store-preview':
        fields(a,('adapter','candidate','assets'));mut=False
        watch(a['adapter'] in STORE_REQUIREMENTS and a['candidate']==r['stable'] and
              exact(a['assets'],STORE_REQUIREMENTS[a['adapter']]) and all(fingerprint(x) for x in a['assets'].values()),
              'store-preview-format')
        out={'adapter':a['adapter'],'release':a['candidate'],'manifest_items':a['assets'],'submitted':False}
    else:raise Denied('unknown-operation')
    if mut:s['audit']=(s['audit']+[{'operation':op,'role':role,'result':'accepted'}])[-128:]
    return mut,out
def server(fd,folder,grants):
    target=folder/'online.json';dfd=os.open(folder,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        # Only one dedicated worker may own a local state directory.
        import fcntl
        l=os.open('online.lock',os.O_CREAT|os.O_NOFOLLOW|os.O_RDWR|os.O_NONBLOCK,0o600,dir_fd=dfd)
        with os.fdopen(l,'rb') as lock:
            st=os.fstat(lock.fileno())
            watch(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and not st.st_mode&0o077,'unsafe-lock')
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            try:s=verify_state(read_regular(target))
            except FileNotFoundError:s=init()
            with socket.socket(fileno=fd) as sock:
                watch(sock.family==socket.AF_UNIX and sock.getpeername() is not None,'private-socket-required')
                sock.settimeout(20)
                with sock.makefile('rwb') as peer:
                    for _ in range(512):
                        wire=peer.readline(MAX+1)
                        if not wire or len(wire)>MAX or not wire.endswith(b'\n'):break
                        try:
                            req=decode(wire)
                            watch(exact(req,('token','op','args')) and type(req['op']) is str
                                  and type(req['args']) is dict,'bad-request')
                            who,role=authenticate(req['token'],grants)
                            watch(role in GRANTS.get(req['op'],()),'denied')
                            trial=deepcopy(s)
                            mut,val=action(trial,who,role,req['op'],req['args'])
                            if mut:
                                b=encode(verify_state(trial));watch(len(b)<MAX//2,'byte-budget')
                                write_new(dfd,'online.json',b,replace=True);s=trial
                            response={'ok':True,'result':val}
                        except Denied as e:response={'ok':False,'code':e.code}
                        except (Fault,ValueError,TypeError,KeyError,RecursionError):response={'ok':False,'code':'bad-request'}
                        peer.write(encode(response));peer.flush()
    finally:os.close(dfd)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--serve-fd',type=int,required=True)
    p.add_argument('--state-dir',type=Path,required=True);p.add_argument('--auth-file',type=Path,required=True);a=p.parse_args()
    try:
        watch(a.state_dir.is_dir() and a.state_dir.resolve()==a.state_dir.absolute()
              and not (a.state_dir.stat().st_mode&0o077),'private-state-directory-required')
        server(a.serve_fd,a.state_dir,roles(a.auth_file))
    except (Denied,Fault,OSError,ValueError) as e:p.exit(2,encode({'code':getattr(e,'code','local-worker-failed')}).decode())
if __name__=='__main__':main()
