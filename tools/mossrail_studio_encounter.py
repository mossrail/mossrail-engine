"""Compile boss encounter plans and evaluate only real fictional arena outcomes."""
import argparse
import io
import tempfile
import zipfile
from copy import deepcopy
from pathlib import Path
from mossrail_document import Workspace,Fault,decode,encode,sha
from mossrail_studio_art_bible import require,keys,integer,slug
from mossrail_studio_encounter_plan import build
from mossrail_studio_encounter_review import review
from mossrail_arena import run as arena,feedback_track
ROOT=Path(__file__).resolve().parents[1]
def run(w,d):
    require(keys(d,('base','archetypes','arena','profiles','difficulties','seeds','strategies','threats')),
            'Unexpected boss encounter manifest.')
    base=decode(w.read(d['base'],128*1024)[0])
    base_hash=sha(encode(base))
    require(type(d['seeds']) is list and 1<=len(d['seeds'])<=8 and all(integer(x,0,2**32-1) for x in d['seeds'])
            and type(d['strategies']) is dict and 'unguarded' in d['strategies'] and 2<=len(d['strategies'])<=7
            and type(d['difficulties']) is dict and 2<=len(d['difficulties'])<=5
            and type(d['profiles']) is dict and 'phases' in d['profiles'],'Invalid matrix.')
    actor=d['profiles']['hero'];boss=d['profiles']['boss'];duration=base['ticks']
    positions={q['id']:q['pos'] for q in base['actors']}
    stage=d['arena']
    require(keys(stage,('id','bounds','archetype_slots')) and slug(stage['id']) and type(stage['bounds']) is list
            and len(stage['bounds'])==2 and all(type(v) is list and len(v)==3 for v in stage['bounds'])
            and all(all(lo<=x<=hi for x,lo,hi in zip(p,*stage['bounds'])) for p in positions.values())
            and set(stage['archetype_slots'])==set(positions)
            and set(stage['archetype_slots'].values())<=set(d['archetypes']),'Arena slots outside their authored bounds.')
    runs=[]; samples={}
    phases=[{k:p[k] for k in ('id','start','end')} for p in d['profiles']['phases']]
    with tempfile.TemporaryDirectory(prefix='studio-boss-') as folder:
        p=Path(folder)
        with Workspace(p,w.engine,read_only=True) as temp:
            def execute(doc):
                f=p/'fight.json';f.write_bytes(encode(doc))
                return arena(temp,'fight.json')
            for difficulty,m in d['difficulties'].items():
                require(slug(difficulty) and keys(m,('damage_ppm','windup_delta')) and
                        integer(m['damage_ppm'],200000,1500000) and integer(m['windup_delta'],-5,20),'Invalid difficulty.')
                for seed in d['seeds']:
                    snapshot=deepcopy(base)
                    snapshot['seed']=seed
                    names={p['ability'] for phase in d['profiles']['phases'] for p in phase['patterns']}
                    for a in snapshot['abilities']:
                        if a['id'] in names:
                            a['damage']=max(1,a['damage']*m['damage_ppm']//1000000)
                            a['windup']=max(1,a['windup']+m['windup_delta'])
                    scout=build(snapshot,{**d['profiles'],'defense':None})
                    baseline=execute(scout['scenario'])
                    for strategy,delay in d['strategies'].items():
                        require(slug(strategy),'Unknown strategy ID.')
                        variant=scout if delay is None else build(snapshot,{**d['profiles'],'defense':delay},
                                                                  observed=baseline['events'])
                        actual=baseline if delay is None else execute(variant['scenario'])
                        ident=f'{difficulty}-{seed}-{strategy}'
                        runs.append({'strategy':strategy,'difficulty':difficulty,'seed':seed,
                                     'scenario':variant['scenario'],'report':actual,'source_sha256':sha(encode(variant['scenario'])),'phases':phases})
                        samples[ident]={'arena_sha256':actual['source_sha256'],'plan':variant['receipt'],
                                        'telegraph_source':'real scout replay, guard generated after observed cast',
                                        'feedback':feedback_track(actual)}
    score=review(runs,actor=actor,threats=d['threats'])
    return {'schema':'mossrail.studio-encounter/v1','design':{'boss':boss,'hero':actor,'archetypes':d['archetypes'],
            'arena':stage,'phases':phases,'ticks':duration},'base_sha256':base_hash,'analysis':score,
            'replays':samples,'scope':'Matched deterministic script probes in fantasy game; cannot certify all strategies or human reaction windows.'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',required=True);a=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:r=run(w,decode(w.read(a.job,256*1024)[0]))
        print(encode(r).decode(),end='')
    except (Fault,OSError,ValueError) as e:p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())
if __name__=='__main__':main()
