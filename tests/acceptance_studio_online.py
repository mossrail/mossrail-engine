"""Run a real local dedicated worker, kill it, reconnect, and restore its data."""
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import decode,encode,sha
def main():
    with tempfile.TemporaryDirectory(prefix='studio-online-') as td:
        root=Path(td);st=root/'state';st.mkdir(0o700);dest=root/'recovery';dest.mkdir(0o700)
        names={'ada':'player','bea':'player','ops':'ops','mod':'moderator','help':'support'}
        creds={k:secrets.token_urlsafe(38) for k in names}
        auth=root/'auth.json';auth.write_bytes(encode([{'token_sha256':sha(creds[k].encode()),'player':k,'role':v}
                                                        for k,v in names.items()]));auth.chmod(0o600)
        def running(folder):
            a,b=socket.socketpair()
            cmd=[sys.executable,str(ROOT/'tools/mossrail_studio_online.py'),'--serve-fd',str(b.fileno()),
                 '--state-dir',str(folder),'--auth-file',str(auth)]
            q=subprocess.Popen(cmd,cwd=ROOT,pass_fds=(b.fileno(),),stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
            b.close();a.settimeout(6)
            return q,a,a.makefile('rwb')
        def send(peer,user,op,args=None,error=None):
            peer.write(encode({'token':creds.get(user,'not-a-valid-token-'*3),'op':op,'args':args or {}}));peer.flush()
            r=decode(peer.readline())
            if error:assert r=={'ok':False,'code':error},r;return
            assert r['ok'],r
            return r['result']
        def stop(q,a,f):
            f.close();a.close()
            assert q.wait(timeout=7)==0,q.stderr.read()
        q,a,f=running(st)
        try:
            assert send(f,'ada','health')['release']=='r1'
            send(f,'unauthorized','health',error='denied')
            send(f,'ada','audit',error='denied')
            send(f,'ada','metric',{'event':'connected'},error='no-consent')
            send(f,'ada','consent',{'enabled':True})
            send(f,'ada','metric',{'event':'connected'})
            send(f,'ada','consent',{'enabled':False})
            send(f,'ada','metric',{'event':'connected'},error='no-consent')
            ticket=send(f,'ada','ticket',{'category':'connection','nonce':'one'})['id']
            send(f,'bea','ticket-status',{'id':ticket},error='ticket-unavailable')
            send(f,'help','ticket-close',{'id':ticket})
            assert send(f,'ada','ticket-status',{'id':ticket})['status']=='closed'
            send(f,'ada','moderate',{'player':'bea','mode':'restricted'},error='denied')
            send(f,'mod','moderate',{'player':'bea','mode':'restricted'})
            send(f,'bea','session',error='player-restricted')
            send(f,'mod','moderate',{'player':'bea','mode':'restored'})
            send(f,'ops','rollout',{'candidate':'r2','percent':25})
            for who in ('ada','bea'):
                pick=int(sha((who+':r2').encode())[:8],16)%100
                assert send(f,who,'session')['release']==('r2' if pick<25 else 'r1')
            send(f,'ops','rollout',{'candidate':'r2','percent':100})
            send(f,'ops','incident',{'tag':'local-outage','phase':'open'})
            store=send(f,'ops','store-preview',{'adapter':'steam-draft','candidate':'r2',
                       'assets':{k:sha(k.encode()) for k in ('depot_candidate','rollback_candidate','localized_copy')}})
            assert not store['submitted']
            out=send(f,'ops','backup');b=root/'backup.json';b.write_bytes(encode(out));b.chmod(0o600)
            assert not out['authentication_material_included'] and all(c.encode() not in b.read_bytes() for c in creds.values())
            assert all(sha(c.encode()).encode() not in b.read_bytes() for c in creds.values())
            observe=send(f,'ops','audit')
            assert observe['counts']=={'connected':1} and 'ada' not in repr(observe)
            q.kill();assert q.wait(timeout=7)!=0
            try:
                f.write(encode({'token':creds['ada'],'op':'health','args':{}}));f.flush()
                assert not f.readline()
            except OSError:pass
        finally:
            try:f.close()
            except OSError:pass
            a.close()
            if q.poll() is None:q.kill();q.wait(timeout=5)
        q,a,f=running(st)
        assert send(f,'ops','health')['release']=='r2'
        send(f,'ops','incident',{'tag':'local-outage','phase':'resolved'})
        assert send(f,'ops','rollback',{'expected':'r2'})['stable']=='r1'
        assert send(f,'ada','session')['release']=='r1'
        stop(q,a,f)
        q,a,f=running(dest)
        empty=send(f,'ops','backup')
        old=decode(b.read_bytes())
        restore={'snapshot':old['snapshot'],'sha256':old['sha256'],'expect_current':empty['sha256']}
        send(f,'ops','restore',{**restore,'sha256':'0'*64},error='restore-conflict')
        assert send(f,'ops','restore',restore)['stable_release']=='r2'
        assert send(f,'ada','session')['release']=='r2'
        assert not send(f,'ada','session')['telemetry_consent']
        assert send(f,'ada','ticket-status',{'id':ticket})['status']=='closed'
        stop(q,a,f)
        sys.stdout.buffer.write(encode({'verified':True,'worker_killed_and_reconnected':True,'staged_rollout_percent':25,
              'stable_after_rollback':'r1','stable_after_independent_restore':'r2',
              'no_auth_material_in_backup':True,'consent_revoked_and_honored':True,
              'ticket_isolated':True,'real_store_submission':False,'transport':'local inherited AF_UNIX socketpair'}))
if __name__=='__main__':main()
