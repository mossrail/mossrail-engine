import argparse,copy,json,sys,tempfile,zipfile
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_grid import sha
from mossrail_art_palette_registry import canonical
from mossrail_art_peer_review import run,replay
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
with tempfile.TemporaryDirectory() as t:
    root=Path(t);report=root/'independent.json'
    report.write_bytes((ROOT/'docs/evidence/art-intelligence/173-independent-review.json').read_bytes())
    pin={'path':report.name,'sha256':sha(report.read_bytes())}
    pairs={'make':('creator','artist'),'review-alias':('reviewer','artist'),'critic':('reviewer','design-agent'),'resolve':('resolver','director'),'coord':('coordinator','coordinator')}
    keys={k:Ed25519PrivateKey.generate() for k in pairs}
    policy={'sessions':{k:{'role':v[0],'principal':v[1],'public_key':keys[k].public_key().public_bytes_raw().hex()} for k,v in pairs.items()}}
    d={'asset':'actor','policy_sha256':sha(canonical(policy)),'events':[]}
    def event(d,s,k,**extra):
        tail=d['events'];body=dict(asset='actor',session=s,kind=k,seq=len(tail)+1,parent=sha(canonical(tail[-1])) if tail else None,revision=pin['sha256'],
        evidence=[pin],note='Evidence supports the review workflow fixture',**extra)
        tail.append(dict(body=body,signature=keys[s].sign(canonical(body)).hex()))
    def reject(s,k,msg):
        c=copy.deepcopy(d);event(c,s,k)
        try:replay(root,policy,c);raise AssertionError('bad review accepted')
        except ValueError as e:assert msg in str(e)
    event(d,'make','submit');reject('review-alias','approve','independent')
    event(d,'coord','unavailable');assert replay(root,policy,d)['status']=='reviewer-unavailable'
    event(d,'critic','critique',ticket='contour');reject('critic','approve','conflicts')
    event(d,'resolve','resolve',ticket='contour');event(d,'critic','approve')
    o=root/'review.zip';r=run(root,policy,d,o)
    assert r['status']=='approved' and r['reviewers']==['design-agent'] and not r['open_conflicts']
    with zipfile.ZipFile(o) as z:assert json.loads(z.read('report.json'))==r
    d['events'][-1]['body']['note']='altered'
    try:replay(root,policy,d);raise AssertionError('forged review accepted')
    except ValueError as e:assert 'bad event signature' in str(e)
a.evidence.write_text(json.dumps({'section':188,'events':[x['kind'] for x in r['history']],'distinct_principal':True,'self_approval_rejected':True,'unresolved_conflict_rejected':True,'forgery_rejected':True,'scope':'synthetic signing sessions using historical independent critique as an evidence attachment; no agent identity attestation'},indent=2)+'\n')
