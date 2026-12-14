"""Versioned, bounded source approvals over trusted build reports."""
import re
from mossrail_document import encode,sha
ID=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z')
PIN=re.compile(r'[0-9a-f]{64}\Z')
def need(ok,msg):
    if not ok:raise ValueError(msg)
def match(rx,s):return type(s) is str and rx.fullmatch(s)
def catalog(built,annotations,prior=None):
    need(type(built) is list and 1<=len(built)<=512 and type(annotations) is dict and len(built)==len(annotations),'Wrong metadata count.')
    old={}
    if prior is not None:
        need(type(prior) is dict and set(prior)=={'schema','entries','ready','digest'} and prior['schema']=='mossrail.studio-asset-catalog/v1'
             and sha(encode({k:v for k,v in prior.items() if k!='digest'}))==prior['digest'],'Prior catalog did not verify.')
        old={r['id']:r for r in prior['entries']};need(len(old)==len(prior['entries'])<=512,'Invalid prior IDs.')
    live={}
    for e in built:
        name=e['id']
        need(match(ID,name) and name not in live and match(PIN,e['source_sha256']) and match(PIN,e['key'])
             and all(type(e[k]) is str and e[k].strip() for k in ('origin','license','author')),'Unverified asset source.')
        a=annotations[name]
        need(type(a) is dict and set(a)=={'caption','tags','kind','variant_of','max_bytes','approved_sha256'}
             and type(a['caption']) is str and 1<=len(a['caption'])<=256 and a['caption'].isprintable() and type(a['tags']) is list and len(a['tags'])<=24
             and all(match(ID,t) for t in a['tags']) and match(ID,a['kind']) and (a['variant_of'] is None or match(ID,a['variant_of']))
             and type(a['max_bytes']) is int and 1<=a['max_bytes']<=128*1024*1024
             and (a['approved_sha256'] is None or match(PIN,a['approved_sha256'])),'Malformed asset annotation.')
        total=sum(t['bytes'] for t in e['artifacts'])
        prior_row=old.get(name);past=[];version=1
        if prior_row:
            version=prior_row['version'];past=list(prior_row['history'])
            need(type(version) is int and 1<=version<=64 and len(past)==version-1,'Malformed prior version.')
            if e['key']!=prior_row['key']:
                need(version<64,'Version ledger capacity exceeded.')
                past.append({k:prior_row[k] for k in ('key','version','source_sha256')});version+=1
            else:need(e['artifacts']==prior_row['artifacts'] and e['source_sha256']==prior_row['source_sha256'],'Unchanged key has different bytes.')
        pin=a['approved_sha256'];status='not-requested' if pin is None else 'declared-match' if pin==e['source_sha256'] else 'stale'
        live[name]={**{k:v for k,v in e.items() if k!='cache_hit'},**a,'version':version,'history':past,
                'approved':status=='declared-match' and total<=a['max_bytes'],'approval':status,'derivative_bytes':total}
    for name in live:
        seen=set()
        while name is not None:
            need(name in live and name not in seen,'Unknown or cyclic variant.')
            seen.add(name);name=live[name]['variant_of']
    doc={'schema':'mossrail.studio-asset-catalog/v1','entries':[live[k] for k in sorted(live)],'ready':all(v['approved'] for v in live.values())}
    return {**doc,'digest':sha(encode(doc))}
