"""Validate, compare, localize, and replay a narrative bible with causal state."""
import argparse
from copy import deepcopy
import subprocess
import tempfile
from pathlib import Path
from mossrail_document import Workspace,Fault,decode,encode,sha
from mossrail_studio_art_bible import require,keys,slug
from mossrail_studio_narrative_validate import validate
ROOT=Path(__file__).resolve().parents[1]
LOCALES=('pt-BR','en')
def catalog(d):
    out={l:{} for l in LOCALES}
    for id,n in d['nodes'].items():
        for l in LOCALES:
            out[l][f'{id}.line']=n['lines'][l]
            for c in n['choices']:
                out[l][f'{id}.choice.{c["id"]}']=c['labels'][l]
    return {'version':1,'fallback':'pt-BR','locales':out}
def path(d, choices, locale):
    require(locale in LOCALES and type(choices) is list and len(choices)<=64 and all(slug(k) for k in choices),'Invalid path or locale.')
    current=d['start'];flags=dict(d['initial_flags']);know=set(d['initial_knowledge'])
    trace=[];last=-1;chronology={x['id']:x['tick'] for x in d['timeline']}
    for step in [*choices,None]:
        n=d['nodes'][current]; tick=chronology[n['after']]
        require(tick>=last,'Narrative choice goes backward in chronology.')
        require(set(n['needs'])<=know,'Unlearned fact gates this dialogue.',node=current)
        matched=[c for c in n['choices'] if all(flags.get(k)==v for k,v in c['guard'].items())]
        details={'node':current,'speaker':n['speaker'],'text':n['lines'][locale],'time':tick,
                 'known_before':sorted(know),'flags_before':dict(flags),'available':[c['id'] for c in matched]}
        if step is None:
            trace.append(details)
            break
        hit=next((c for c in matched if c['id']==step),None)
        require(hit is not None,'Choice is incompatible with flags or unavailable.',node=current,choice=step)
        flags.update(hit['set']);know.update(hit['learn'])
        details.update(choice=step,choice_text=hit['labels'][locale],flags_after=dict(flags),learned=hit['learn'])
        trace.append(details);current=hit['to'];last=tick
    arcs=[id for id,labels in d['arcs'].items() if [x['node'] for x in trace]==labels]
    return {'locale':locale,'path':trace,'consequences':flags,'knowledge':sorted(know),
            'final_node':current,'finished':not d['nodes'][current]['choices'],'arcs':arcs}
def native(w, d):
    strings=catalog(d)
    with tempfile.TemporaryDirectory(prefix='studio-story-') as tmp:
        p=Path(tmp)/'story.json';p.write_bytes(encode(strings))
        v=subprocess.run([str(w.engine),'localization','validate',str(p)],capture_output=True,check=True,timeout=8)
        results={}
        for l in LOCALES:
            q=subprocess.run([str(w.engine),'localization','resolve',str(p),l,d['start']+'.line'],capture_output=True,check=True,timeout=8)
            results[l]=q.stdout.decode().strip()
    return {'catalog_sha256':sha(encode(strings)),'strings_per_language':len(strings['locales']['en']),
            'native_validation':v.stdout.decode().strip(),'native_opening':results}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--bible',required=True);p.add_argument('--plan')
    p.add_argument('--compare');p.add_argument('--patch');p.add_argument('--locale',default='pt-BR')
    p.add_argument('--catalog',action='store_true');o=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:
            read=lambda x:decode(w.read(x,256*1024)[0])
            d=read(o.bible)
            if o.patch:
                patch=read(o.patch);require(type(patch) is dict and patch.keys()<=d.keys(),'Patch may replace declared bible sections only.')
                d={**d,**patch}
            checked=validate(d)
            require(checked['passed'],'Bible validation reported contradictions.',validation=checked)
            if o.catalog:
                payload=catalog(d)
            elif o.patch and not (o.plan or o.compare):
                payload=d
            else:
                payload={'schema':'mossrail.studio-narrative/v1','bible_sha256':sha(encode(d)),'validation':checked,'localization':native(w,d)}
                if o.plan:
                    choices=read(o.plan)
                    require(type(choices) is dict,'Expected a named choice-route table.')
                    payload['paths']={name:path(d,seq,o.locale) for name,seq in choices.items()}
                if o.compare:
                    other=read(o.compare); validate(other)
                    payload['diff']={'changed':sorted(k for k in d if d[k]!=other.get(k)),
                                     'new_nodes':sorted(d['nodes'].keys()-other['nodes'].keys()),
                                     'removed_nodes':sorted(other['nodes'].keys()-d['nodes'].keys())}
        print(encode(payload).decode(),end='')
    except (Fault,OSError,ValueError,subprocess.SubprocessError) as e:p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())
if __name__=='__main__':main()
