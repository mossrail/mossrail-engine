"""Art 186: append-only, dependency-pinned artistic decisions and lookups."""
import argparse,json,re
from pathlib import Path
from mossrail_art_grid import need,sha,rawzip
from mossrail_art_palette_registry import canonical,name

KINDS={'guide','decision','approved-example','exception'}
def pinned(root,q):
    p=(root/q['path']).resolve()
    need(p.is_relative_to(root) and bool(re.fullmatch('[0-9a-f]{64}',q['sha256'])),'invalid dependency pin')
    if not p.is_file():return 'missing'
    need(p.stat().st_size<=32*1024*1024,'art memory dependency too large')
    return 'current' if sha(p.read_bytes())==q['sha256'] else 'stale'
def validate(db):
    need(db['schema']=='mossrail.art-memory/v1' and 0<=len(db['history'])<=256,'invalid history')
    revs={};prev=None
    for i,event in enumerate(db['history'],1):
        content={k:v for k,v in event.items() if k!='digest'}
        need(event['revision']==i and event['parent']==prev and event['digest']==sha(canonical(content)),'invalid memory hash chain')
        row=event['record'];k=name(row['id']);need(row['kind'] in KINDS and 4<=len(row['text'].strip())<=4000,'invalid art memory record')
        need(row['version']==revs.get(k,0)+1,'nonmonotonic record version');revs[k]=row['version']
        tags=row['selectors'];need(1<=len(tags)<=16 and len(set(tags))==len(tags),'missing or repeated selector')
        for tag in tags:
            if tag!='*':name(tag)
        need(len(row['dependencies'])<=16 and (row['kind']!='approved-example' or len(row['dependencies'])>=1),'example needs an approved asset pin')
        prev=event['digest']
    return prev

def append(root,db,request):
    head=validate(db);need(request['expect_head']==head,'stale art memory head')
    row=request['record'];need(all(pinned(root,q)=='current' for q in row['dependencies']),'stale dependency at write')
    event=dict(parent=head,revision=len(db['history'])+1,record=row);event['digest']=sha(canonical(event))
    new={'schema':db['schema'],'history':db['history']+[event]};validate(new);return new

def query(root,db,asset,tags=(),revision=None):
    head=validate(db);name(asset);tags={name(x) for x in tags}|{asset,'*'}
    history=db['history'];limit=len(history) if revision is None else revision
    need(type(limit) is int and 0<=limit<=len(history),'unknown memory revision')
    current={e['record']['id']:e for e in history[:limit]};results=[]
    for e in current.values():
        row=e['record'];match=sorted(tags&set(row['selectors']))
        if not match:continue
        deps=[{**q,'state':pinned(root,q)} for q in row['dependencies']]
        results.append({**row,'revision':e['revision'],'matches':match,'dependencies':deps,'active':all(q['state']=='current' for q in deps)})
    results.sort(key=lambda r:(asset not in r['matches'],r['kind'],r['id']))
    return dict(operation='art.186',head=head,as_of=limit,asset=asset,records=results,stale_ids=[r['id'] for r in results if not r['active']])

def run(verb,root,dbfile,jobfile,out):
    db=json.loads(dbfile.read_text());req=json.loads(jobfile.read_text())
    if verb=='append':
        db=append(root,db,req);report={'operation':'art.186','head':validate(db),'revision':len(db['history'])}
    else:report=query(root,db,req['asset'],req.get('tags',[]),req.get('revision'))
    rawzip(out,{'memory.json':canonical(db),'report.json':canonical(report)});return db,report
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('verb',choices=['append','query']);p.add_argument('root',type=Path);p.add_argument('db',type=Path);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:run(a.verb,a.root.resolve(),a.db,a.job,a.out)
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Memory: '+str(e)+'\n')
