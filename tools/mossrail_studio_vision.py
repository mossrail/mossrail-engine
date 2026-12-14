"""Check pinned creative requirements against a real Ronda Neon slice."""
import argparse,hashlib,json,subprocess,tempfile
from pathlib import Path
from mossrail_document import Workspace,address,decode
ROOT=Path(__file__).resolve().parents[1]
KINDS={'interact','dialogue_end','goal'}
def need(ok,note):
    if not ok:raise ValueError(note)
def sha(b):return hashlib.sha256(b).hexdigest()
def validate(w,doc,observe=True):
    required={'schema','project','input','pillars','audience','fantasy','identity','scope','authorized_refs','decisions','success'}
    need(type(doc) is dict and set(doc)==required and doc['schema']=='mossrail.studio-vision/v1','Invalid creative plan.')
    clean=lambda t:type(t) is str and 0<len(t.strip())<=350 and t.isprintable()
    need(all(clean(doc[k]) for k in ('audience','fantasy','identity')),'Creative audience, narrative and identity required.')
    scope=doc['scope'];success=doc['success']
    need(type(scope) is dict and set(scope)=={'max_frames','allowed_mechanics'} and type(scope['max_frames']) is int and 1<=scope['max_frames']<=300 and
         type(scope['allowed_mechanics']) is list and 1<=len(scope['allowed_mechanics'])<=12 and all(clean(x) for x in scope['allowed_mechanics']),'Invalid slice constraints.')
    need(type(success) is dict and set(success)=={'required_events','goal_by_frame'} and type(success['required_events']) is list and
         len(success['required_events'])==len(set(success['required_events'])) and {'interact','goal'}<=set(success['required_events'])<=KINDS and
         type(success['goal_by_frame']) is int and 0<=success['goal_by_frame']<scope['max_frames'],'Invalid native success metrics.')
    pillars=doc['pillars'];needs={}
    need(type(pillars) is list and 2<=len(pillars)<=12,'Expected at least two creative pillars.')
    for p in pillars:
        need(type(p) is dict and set(p)=={'id','text','events'} and clean(p['id']) and p['id'] not in needs and clean(p['text'])
             and type(p['events']) is list and 1<=len(p['events'])<=3 and set(p['events'])<=KINDS,'Pillar requires observed traceability.')
        needs[p['id']]=p['events']
    decisions=doc['decisions']
    need(type(decisions) is list and 2<=len(decisions)<=24,'Missing considered alternatives.')
    for d in decisions:
        need(type(d) is dict and set(d)=={'pillar','option','rejected','why'} and d['pillar'] in needs
             and all(clean(d[k]) for k in ('option','rejected','why')) and d['option']!=d['rejected'],'Decision needs traceable tradeoff.')
    need({d['pillar'] for d in decisions}==set(needs),'A pillar lacks a decision record.')
    refs={}
    need(type(doc['authorized_refs']) is list and 2<=len(doc['authorized_refs'])<=32,'Bounded authorized references required.')
    for a in doc['authorized_refs']:
        need(type(a) is dict and set(a)=={'path','sha256'} and a['path'] not in refs,'Invalid reference identity.')
        raw=w.read(a['path'],8*1024*1024)[0];need(sha(raw)==a['sha256'],'Authorized reference checksum mismatch.')
        refs[a['path']]=raw
    need(doc['project'] in refs and doc['input'] in refs,'Project and replay must be pinned.')
    need('goal' in {e for es in needs.values() for e in es},'Goal is not traceable to a pillar.')
    game=decode(refs[doc['project']])
    available={'move'}|({'interact'} if game.get('actors') else set())|({'goal'} if game.get('goal') is not None else set())
    out={'schema':'mossrail.studio-vision-result/v1','pins':{x:sha(v) for x,v in refs.items()},'observed':False,'goal_frame':None,
         'requirements':needs,'findings':[{'kind':'mechanic-missing','mechanic':k} for k in scope['allowed_mechanics'] if k not in available]}
    if not observe:return out
    base=Path(doc['project']).parent
    with tempfile.TemporaryDirectory(prefix='mossrail-vision-') as name:
        t=Path(name)
        for r in set(game['sprites'].values())|set(game['sfx'].values())|set(game['music']['tracks'])|{m['atlas'] for m in game['materials'] if 'atlas' in m}:
            address(r); dst=t/r;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(w.read(str(base/r),2*1024*1024)[0])
        (t/'project.json').write_bytes(refs[doc['project']]);(t/'input.json').write_bytes(refs[doc['input']])
        p=subprocess.run([str(w.engine),'--project','project.json','--input','input.json','--frames',str(scope['max_frames']),'--headless','1','--out','proof'],cwd=t,stdin=subprocess.DEVNULL,capture_output=True,timeout=30)
        need(p.returncode==0,'Native replay rejected creative review.')
        raw=(t/'proof/telemetry.json').read_bytes();need(len(raw)<=8*1024*1024,'Native replay trace too large.')
        events={}
        for frame in decode(raw)['frames']:
            for item in frame['events']:
                if item['type'] in KINDS:events.setdefault(item['type'],frame['frame'])
    for p,e in needs.items():
        for k in e:
            if k not in events:out['findings'].append({'kind':'missing-pillar-event','pillar':p,'event':k})
    if any(k not in events for k in success['required_events']) or events.get('goal',301)>success['goal_by_frame']:
        out['findings'].append({'kind':'success-criteria-fail','target_tick':success['goal_by_frame']})
    return {**out,'observed':True,'goal_frame':events.get('goal'),'events':events,'telemetry_sha256':sha(raw),'passed':not out['findings']}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--plan',required=True);p.add_argument('--structure-only',action='store_true');o=p.parse_args()
    with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:
        d=decode(w.read(o.plan,128*1024)[0]);r=validate(w,d,not o.structure_only)
    print(json.dumps(r,ensure_ascii=False))
    if r['findings']:raise SystemExit(3)
