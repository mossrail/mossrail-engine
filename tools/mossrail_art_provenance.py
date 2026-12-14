"""Art 191: inventory artifact provenance and gate release by project policy."""
import argparse,json,re
from pathlib import Path
from mossrail_art_grid import need,rawzip,sha
from mossrail_art_memory import pinned
from mossrail_art_palette_registry import canonical,name
from mossrail_art_peer_review import replay

def verify(root,policy,d):
    need(d['policy_sha256']==sha(canonical(policy)),'stale provenance policy')
    usage=name(d['usage']);need(usage in policy['usages'],'unknown use')
    allowed=set(policy['usages'][usage]);rows=d['records'];need(1<=len(rows)<=512,'rights inventory quota')
    catalog={};issues={};traces={}
    def flag(k,reason):issues.setdefault(k,set()).add(reason)
    for row in rows:
        k=name(row['id']);need(k not in catalog,'duplicate provenance ID');catalog[k]=row
        need(re.fullmatch('[0-9a-f]{64}',row['artifact']['sha256']),'invalid output hash')
        if pinned(root,row['artifact'])!='current':flag(k,'artifact-pin-not-current')
        for a in ('origin','license'):
            if not row.get(a) or row[a]=='unknown':flag(k,a+'-unknown')
        if row.get('license') not in allowed:flag(k,'license-not-allowed-for-use')
        if usage not in row.get('allowed_uses',[]):flag(k,'record-does-not-grant-use')
        tool=row.get('tool',{});need(set(tool)<= {'name','version'},'unknown tool metadata')
        if not tool.get('name'):flag(k,'tool-unknown')
        if not tool.get('version'):tool={**tool,'version':None}
        if row.get('origin') not in ('generated','authored','licensed','derived','unknown',None):flag(k,'unrecognized-origin')
        parents=row.get('sources',[]);need(len(parents)<=16 and len(set(parents))==len(parents),'invalid source list')
        if row.get('origin')=='derived' and not parents:flag(k,'derived-without-sources')
        if parents and not row.get('transformations'):flag(k,'transformations-not-recorded')
        if row.get('origin')=='licensed':
            evidence=row.get('grant')
            if not evidence or pinned(root,evidence)!='current':flag(k,'grant-not-pinned')
        review=row.get('approval')
        accepted=None
        if review:
            r=review['policy']
            if sha(canonical(r))!=policy.get('review_policy_sha256'):flag(k,'approval-policy-mismatch')
            else:
                x=replay(root,r,review['ledger'])
                if x['status']!='approved' or x['revision']!=row['artifact']['sha256'] or x['asset']!=k:flag(k,'approval-does-not-cover-revision')
                else:accepted=x['head']
        if policy.get('approval_required') and not accepted:flag(k,'release-approval-missing')
        traces[k]={'artifact':row['artifact'],'origin':row.get('origin') or 'unknown','license':row.get('license') or 'unknown','tool':tool,
            'sources':parents,'transformations':row.get('transformations',[]),'allowed_uses':row.get('allowed_uses',[]),'grant':row.get('grant'),'approval_head':accepted}
    visited={}
    def deps(k,stack):
        if k in stack:raise ValueError('cyclic provenance graph')
        if k in visited:return visited[k]
        stack=stack|{k};all_anc=set()
        for b in traces[k]['sources']:
            name(b)
            if b not in traces:flag(k,'unknown-dependency:'+b);continue
            all_anc|={b}|deps(b,stack)
            if b in issues:flag(k,'blocked-dependency:'+b)
        visited[k]=all_anc
        return all_anc
    targets=d['release'];need(1<=len(targets)<=512 and set(targets)<=set(catalog),'unknown release asset')
    for k in sorted(traces):traces[k]['ancestors']=sorted(deps(k,set()))
    blockers={k:sorted(v) for k,v in issues.items() if k in targets or any(k in traces[t]['ancestors'] for t in targets)}
    return dict(operation='art.191',usage=usage,policy_sha256=d['policy_sha256'],release=targets,publishable=not blockers,blockers=blockers,
       artifacts=traces,other_project_issues={k:sorted(v) for k,v in issues.items() if k not in blockers},
       scope='project attestations and policy enforcement, not an independent determination of rights')
def run(root,policy,d,out):
    r=verify(root,policy,d);rawzip(out,{'rights-inventory.json':canonical(r)});return r
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('policy',type=Path);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:
        r=run(a.root.resolve(),json.loads(a.policy.read_text()),json.loads(a.job.read_text()),a.out)
        if not r['publishable']:p.exit(1,'Art Provenance: release blocked by project policy\n')
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Provenance: '+str(e)+'\n')
