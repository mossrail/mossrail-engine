"""Trace a bounded Studio release scope to pinned, non-stub evidence."""
import argparse
import ast
import re
import sys
from pathlib import Path
from collections import Counter
from mossrail_document import Workspace, Fault, decode, encode, sha

ROOT=Path(__file__).resolve().parents[1]
KEY=re.compile(r'[a-z][a-z0-9-]{0,47}\Z')
CLAUSE=re.compile(r'^- \[ \] (SG-\d{2,3}\.\d{2})\s+—\s+(.+)$',re.M)
PIN=re.compile(r'[a-f0-9]{64}\Z')

def need(v,msg):
    if not v:raise ValueError(msg)
def shape(x,k):return type(x) is dict and set(x)==set(k)
def ident(x):return type(x) is str and KEY.fullmatch(x)
def words(x):return type(x) is str and 4<=len(x)<=500 and x.isprintable()
def n(x,lo,hi):return type(x) is int and lo<=x<=hi
def doc(ws,d,cap):
    need(shape(d,('path','sha256')) and type(d['sha256']) is str and PIN.fullmatch(d['sha256']),'Invalid trace file pin.')
    raw=ws.read(d['path'],cap)[0];need(sha(raw)==d['sha256'],'Trace file hash changed.')
    return raw
def staged_check(raw, symbol=None):
    t=ast.parse(raw)
    if symbol is None:
        need(any(isinstance(x,ast.Assert) for x in ast.walk(t)),'Test contains no executable assertion.')
        return
    node=next((x for x in t.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef)) and x.name==symbol),None)
    def substantive(x):
        return not isinstance(x,(ast.Pass,ast.Raise,ast.Return,ast.Expr)) or (
            isinstance(x,(ast.Raise,ast.Return,ast.Expr)) and
            getattr(x,'value',None) is not None and not isinstance(x.value,ast.Constant))
    need(node and sum(substantive(x) for x in ast.walk(node) if isinstance(x,ast.stmt) and x is not node)>=2,'Source entry point is absent or a stub.')
def predicate(d,p):
    need(shape(p,('selector','op','value')) and type(p['selector']) is list and 1<=len(p['selector'])<=8
         and all(type(k) in (str,int) for k in p['selector']) and p['op'] in ('eq','gte'),'Invalid evidence predicate.')
    try:
        for k in p['selector']:
            if type(k) is int:need(k>=0,'Negative array selector is invalid.')
            d=d[k]
    except (KeyError,TypeError,IndexError):return False
    v=p['value']
    return type(v) is type(d) and (d==v if p['op']=='eq' else type(d) in (int,float) and d>=v)
def report(ws,p):
    need(shape(p,('version','spec','milestones','scope','baseline_scope','scope_changes','tasks','budget',
                  'risks','decisions')) and p['version']==1,'Invalid Studio governance plan.')
    spec=doc(ws,p['spec'],512*1024).decode(); known=dict(CLAUSE.findall(spec))
    need(known,'Pinned specification has no Studio clauses.')
    milestones=p['milestones'];need(type(milestones) is dict and milestones and
                                    all(ident(k) and words(v) for k,v in milestones.items()),'Invalid milestones.')
    decisions=p['decisions'];need(type(decisions) is dict and all(ident(k) and words(v) for k,v in decisions.items()),
                                 'Invalid scope decisions.')
    def scope(v):
        need(type(v) is list and 1<=len(v)<=128 and len(set(v))==len(v) and all(x in known for x in v),'Invalid clause scope.')
        return set(v)
    before=scope(p['baseline_scope']);final=scope(p['scope'])
    need(type(p['scope_changes']) is list and len(p['scope_changes'])<=16,'Invalid scope change list.')
    current=set(before)
    for d in p['scope_changes']:
        need(shape(d,('decision','add','remove')) and d['decision'] in decisions
             and all(type(d[k]) is list and len(set(d[k]))==len(d[k]) and all(x in known for x in d[k])
                     for k in ('add','remove')),'Scope mutation lacks a verified decision.')
        add,remove=set(d['add']),set(d['remove'])
        need(not add&current and remove<=current and not add&remove,'Scope mutation is inconsistent.')
        current=(current-remove)|add
    need(current==final,'Current scope differs from the accepted mutation log.')
    budget=p['budget'];need(type(budget) is dict and budget and all(ident(k) and n(v,1,10000) for k,v in budget.items()),
                            'Invalid discipline credit limits.')
    tasks={};covered=set()
    for t in p['tasks']:
        need(shape(t,('id','clause','milestone','discipline','cost','deps','acceptance','trace','review'))
             and ident(t['id']) and t['id'] not in tasks and t['clause'] in final and t['clause'] not in covered
             and t['milestone'] in milestones and t['discipline'] in budget and n(t['cost'],1,10000)
             and type(t['deps']) is list and all(ident(i) for i in t['deps'])
             and len(set(t['deps']))==len(t['deps']) and words(t['acceptance']),'Invalid or duplicated backlog task.')
        tasks[t['id']]=t;covered.add(t['clause'])
    need(covered==final,'A frozen scope clause is missing a backlog task.')
    seen={};pending=set(tasks);spent=Counter();r=[]
    while pending:
        ready=sorted(i for i in pending if set(tasks[i]['deps'])<=seen.keys())
        need(ready,'Backlog has a missing dependency or cycle.')
        for i in ready:
            t=tasks[i];tr=t['trace'];claimed=t['review'];why=[];links=None
            if any(seen[x]!='accepted' for x in t['deps']):why.append('dependency-not-accepted')
            if tr is None or claimed is None:why.append('no-verified-delivery')
            else:
                try:
                    need(shape(tr,('source','symbol','test','artifact','assertions')) and type(tr['symbol']) is str and tr['symbol'].isidentifier()
                         and type(tr['assertions']) is list and 1<=len(tr['assertions'])<=12,'Incomplete trace.')
                    need(shape(claimed,('reviewer','discipline','test_pin','verdict')) and words(claimed['reviewer'])
                         and claimed['discipline']==t['discipline'] and claimed['test_pin']==tr['test']['sha256']
                         and claimed['verdict']=='accepted','Review mismatches discipline or test revision.')
                    staged_check(doc(ws,tr['source'],1024*1024),tr['symbol'])
                    staged_check(doc(ws,tr['test'],1024*1024))
                    proof=decode(doc(ws,tr['artifact'],2*1024*1024))
                    need(type(proof) is dict and proof.get('verified') is True,'Evidence did not record a successful test.')
                    need(all(predicate(proof,g) for g in tr['assertions']),'Evidence does not meet this task criterion.')
                    links={k:tr[k] for k in ('source','test','artifact')}
                except (OSError,Fault,ValueError,SyntaxError,KeyError,TypeError) as e:
                    why.append(str(getattr(e,'data',{}).get('message',e))[:300])
            status='blocked' if why and (links is not None or tr is not None) else 'pending' if why else 'accepted'
            if status=='accepted':spent[t['discipline']]+=t['cost']
            seen[i]=status;r.append({'id':i,'clause':t['clause'],'requirement':known[t['clause']],
                             'milestone':t['milestone'],'discipline':t['discipline'],'state':status,
                             'acceptance':t['acceptance'],'links':links,'problems':why})
        pending.difference_update(ready)
    risks=p['risks'];need(type(risks) is list and len(risks)<=32,'Invalid risk register.')
    for q in risks:
        need(shape(q,('task','severity','owner','mitigation')) and q['task'] in tasks
             and q['severity'] in ('low','medium','high') and ident(q['owner']) and words(q['mitigation']),
             'Risk must trace to a task and a mitigation owner.')
    stat=Counter(seen.values())
    return {'schema':'mossrail.studio-governance/v1','scope':sorted(final),
            'summary':{'accepted':stat['accepted'],'pending':stat['pending'],'blocked':stat['blocked'],'total':len(final)},
            'milestones':{k:{'title':v,'accepted':sum(x['state']=='accepted' for x in r if x['milestone']==k),
                             'total':sum(x['milestone']==k for x in r)} for k,v in milestones.items()},
            'budgets':{k:{'limit_credits':v,'planned_credits':sum(q['cost'] for q in tasks.values() if q['discipline']==k),
                          'accepted_credits':spent[k],'within':sum(q['cost'] for q in tasks.values() if q['discipline']==k)<=v}
                       for k,v in budget.items()},'risks':risks,'decisions':decisions,'scope_history':p['scope_changes'],
            'tasks':r,'verified_refs':sum(len(t['links'] or {}) for t in r),
            'limits':'Declared review labels and test receipts; pins provide integrity, not identity. Credits are planning, not time or invoices.'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--plan',required=True)
    a=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:
            data=w.read(a.plan,256*1024)[0];r=report(w,decode(data))
        sys.stdout.buffer.write(encode({**r,'plan_sha256':sha(data)}))
        return 3 if r['summary']['blocked'] or not all(v['within'] for v in r['budgets'].values()) else 0
    except (Fault,OSError,ValueError,TypeError,KeyError,SyntaxError) as e:
        p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
