"""Art 188: signed, session-separated artistic review, conflicts and handoffs."""
import argparse,json,re
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature
from mossrail_art_grid import need,sha,rawzip
from mossrail_art_palette_registry import canonical,name
from mossrail_art_memory import pinned

def replay(root,policy,ledger):
    need(sha(canonical(policy))==ledger['policy_sha256'],'stale review policy')
    sessions=policy['sessions'];need(1<=len(sessions)<=64,'session quota')
    keys={};principals={}
    for k,v in sessions.items():
        name(k);public=v['public_key']
        need(re.fullmatch('[a-f0-9]{64}',public) and public not in principals,'duplicate or invalid session key')
        principals[public]=name(v['principal']);keys[k]=Ed25519PublicKey.from_public_bytes(bytes.fromhex(public))
        need(v['role'] in ('creator','reviewer','resolver','coordinator'),'invalid review role')
    st={'status':'not-submitted','asset':name(ledger['asset']),'history':[],'reviewers':[],'open_conflicts':[]}
    tail=None;approved={};conflicts={}
    need(len(ledger['events'])<=256,'event quota')
    for v in ledger['events']:
        e=v['body'];sid=e['session'];s=sessions[sid];user=s['principal'];k=e['kind'];rev=e['revision']
        need(e['parent']==tail and e['asset']==st['asset'] and e['seq']==len(st['history'])+1,'broken session event chain')
        need(re.fullmatch('[a-f0-9]{64}',rev) and re.fullmatch('[a-f0-9]{128}',v['signature']),'invalid signature payload')
        try:keys[sid].verify(bytes.fromhex(v['signature']),canonical(e))
        except InvalidSignature:raise ValueError('bad event signature') from None
        if k=='submit':
            need(s['role']=='creator' and st['status'] in ('not-submitted','changes-requested','waiting-review','reviewer-unavailable'),'only creator may submit a new revision')
            need(rev!=st.get('revision') and len(e['evidence'])>=1,'revision needs pinned evidence')
            need(st.get('creator',user)==user,'creator principal cannot change implicitly')
            approved={};conflicts={}
            st.update(status='waiting-review',creator=user,creator_session=sid,revision=rev)
        else:
            need(st.get('revision')==rev and st['status']!='not-submitted','review of wrong revision')
            if k in ('critique','approve'):
                need(s['role']=='reviewer' and sid!=st['creator_session'] and user!=st['creator'],'reviewer must be independent of creator')
                need(st['status'] in ('waiting-review','changes-requested','reviewer-unavailable','approved'),'invalid review state')
                if k=='critique':
                    ticket=name(e['ticket']);need(ticket not in conflicts and len(e['note'].strip())>=10 and bool(e['evidence']),'critique needs notes and pinned evidence')
                    conflicts[ticket]=user;approved={};st['status']='changes-requested'
                else:
                    need(not conflicts and len(e['note'].strip())>=10 and bool(e['evidence']),'resolve conflicts and pin approval evidence first')
                    approved[user]=sid
                    st['status']='approved' if len(approved)>=policy.get('min_reviewers',1) else 'waiting-review'
            elif k=='resolve':
                ticket=name(e['ticket']);need(ticket in conflicts and s['role']=='resolver' and user not in (st['creator'],conflicts[ticket]),'resolution must be independent of both positions')
                need(len(e['note'].strip())>=10 and len(e['evidence'])>=1,'resolution must cite evidence or patch')
                conflicts.pop(ticket);st['status']='changes-requested' if conflicts else 'waiting-review'
            elif k=='unavailable':
                need(s['role']=='coordinator' and not approved and not conflicts and st['status'] in ('waiting-review','reviewer-unavailable') and len(e['note'].strip())>=10,'invalid unavailability event')
                st.update(status='reviewer-unavailable',last_unavailability=e['note'])
            else:raise ValueError('unsupported review event')
        need(len(e['evidence'])<=16 and all(pinned(root,q)=='current' for q in e['evidence']),'stale peer-review evidence')
        tail=sha(canonical(v));st['history'].append(dict(sequence=e['seq'],revision=rev,session=sid,principal=user,kind=k,event_sha256=tail,note=e.get('note'),ticket=e.get('ticket'),evidence=e['evidence']))
    st.update(reviewers=sorted(approved),open_conflicts=sorted(conflicts),head=tail,operation='art.188');return st

def run(root,policy,ledger,out):
    need(type(policy.get('min_reviewers',1)) is int and 1<=policy.get('min_reviewers',1)<=8,'invalid minimum quorum')
    r=replay(root,policy,ledger);rawzip(out,{'report.json':canonical(r)});return r
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('policy',type=Path);p.add_argument('ledger',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:run(a.root.resolve(),json.loads(a.policy.read_text()),json.loads(a.ledger.read_text()),a.out)
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Peer Review: '+str(e)+'\n')
