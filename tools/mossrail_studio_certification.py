"""Paired native project benchmarks and an optional blinded review packet."""
import argparse
from io import BytesIO
from pathlib import Path
from random import Random
from statistics import median
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile
from PIL import Image
from mossrail_document import Workspace, decode, encode, sha, Fault
from mossrail_profiler_process import launch
from mossrail_studio_perf import digest,quant

ROOT=Path(__file__).resolve().parents[1]
ENGINE=ROOT/'build/engine'
DEMO=ROOT/'demos/portable/ronda-neon-gerador'
def need(x,msg):
    if not x:raise ValueError(msg)
def zip_result(files):
    f=BytesIO()
    with ZipFile(f,'w',ZIP_DEFLATED) as z:
        for k,v in sorted(files.items()):z.writestr(k,v)
    return f.getvalue()
def copy_image(raw):
    f=BytesIO()
    with Image.open(BytesIO(raw)) as im:im.convert('RGB').save(f,format='PNG')
    return f.getvalue()
def trial(e,project,input_file,frames,out):
    q=launch([str(e),'--project',str(project),'--input',str(input_file),'--profile','1','--frames',str(frames),
              '--scale','1','--capture','2','--out',str(out)],out.parent)
    raw=(out/'telemetry.json').read_bytes();d=decode(raw)
    timing=decode((out/'profile.json').read_bytes())
    rows=sorted((v['tick'],v['duration_ns']) for v in timing['events'] if v['phase']=='frame')
    need([t for t,_ in rows]==list(range(frames)) and timing['dropped']==0,'Profile has holes.')
    all_ns=[n for _,n in rows]
    img=copy_image((out/'screenshot.png').read_bytes())
    events=[(r['frame'],v['type']) for r in d['frames'] for v in r['events'] if v['type'] in ('goal','interact','land','coin')]
    warnings=sum(len(r['warnings']) for r in d['frames'])
    return {'timings_ns':all_ns,'steady_percentiles':quant(all_ns[10:]),'telemetry_sha256':sha(raw),
            'screenshot_sha256':sha(img),'resolution':d['resolution'],'events':events,'warning_occurrences':warnings,
            'process':q,'disk_output_bytes':sum(p.stat().st_size for p in out.iterdir() if p.is_file())},raw,img
def evaluations(ws,review,assignments):
    if review is None:return None
    d=decode(ws.read(review,128*1024)[0])
    need(type(d) is dict and set(d)=={'explicit_consent','ratings'} and d['explicit_consent'] is True
         and type(d['ratings']) is list and len(d['ratings'])==len(assignments),'Blinded ratings must cover every supplied card and record consent.')
    src=set(assignments);result={}
    for r in d['ratings']:
        need(type(r) is dict and set(r)=={'card','art','enjoyment','hands_on'} and r['card'] in src
             and type(r['art']) is int and 1<=r['art']<=5 and type(r['hands_on']) is bool
             and ((type(r['enjoyment']) is int and 1<=r['enjoyment']<=5) if r['hands_on'] else r['enjoyment'] is None),
             'Invalid or repeated blinded rating.')
        src.remove(r['card']);result[r['card']]={k:r[k] for k in ('art','enjoyment','hands_on')}
    return result
def resource_receipt(ws,ref):
    if ref is None:return None
    d=decode(ws.read(ref,32768)[0])
    need(type(d) is dict and set(d)=={'reference','candidate'},'Provide a resource receipt per benchmark build.')
    for a in d.values():
        need(type(a) is dict and set(a)=={'human_interventions','input_tokens','output_tokens','cost_minor_units','currency'}
             and all(type(a[k]) is int and 0<=a[k]<=10**12 for k in
                     ('human_interventions','input_tokens','output_tokens','cost_minor_units'))
             and type(a['currency']) is str and len(a['currency'])==3 and a['currency'].isupper(),
             'Invalid resource receipt.')
    return d
def run(w,cfg,reference):
    need(type(cfg) is dict and set(cfg)=={'blind_seed','repetitions','scene_frames','review','resource_receipt'}
         and type(cfg['blind_seed']) is int and 0<=cfg['blind_seed']<=2**31-1 and type(cfg['repetitions']) is int
         and 2<=cfg['repetitions']<=4 and type(cfg['scene_frames']) is int and 200<=cfg['scene_frames']<=260,
         'Invalid paired benchmark plan.')
    resources=resource_receipt(w,cfg['resource_receipt']);files={};blind={};mapping={};summary={}
    rng=Random(cfg['blind_seed'])
    with tempfile.TemporaryDirectory(prefix='studio-certification-') as fd:
        work=Path(fd);platformer=work/'platformer'
        subprocess.run([str(ENGINE),'--new',str(platformer),'--template','platformer'],check=True,cwd=ROOT,
                       stdin=subprocess.DEVNULL,capture_output=True,timeout=10)
        for scene,project,inp in [('ronda-neon',DEMO/'project.json',DEMO/'input.json'),
                                  ('platformer',platformer/'project.json',ROOT/'tests/fixtures/platformer-input.json')]:
            pins={'project_sha256':digest(project),'input_sha256':digest(inp)}
            runs={arm:[] for arm in ('reference','candidate')}
            assigned={}; order_by_run=[]; last={}
            for i in range(cfg['repetitions']):
                arms=('reference','candidate') if i%2==0 else ('candidate','reference')
                order_by_run.append(list(arms))
                for a in arms:
                    r,t,img=trial(reference if a=='reference' else ENGINE,project,inp,cfg['scene_frames'],work/f'{scene}-{i}-{a}')
                    runs[a].append(r)
                    files[f'raw/{scene}-{i}-{a}.telemetry.json']=t
                    last[a]=img
            for a in ('reference','candidate'):
                card=f'card-{rng.randrange(1<<48):012x}';need(card not in mapping,'Unexpected duplicate blind card.')
                blind[card+'.png']=last[a];mapping[card]={'scene':scene,'arm':a};assigned[a]=card
            all_runs=[v for a in runs.values() for v in a]
            playable=any(kind=='goal' for _,kind in all_runs[0]['events'])
            same_trace=len({r['telemetry_sha256'] for r in all_runs})==1
            same_pixels=len({r['screenshot_sha256'] for r in all_runs})==1
            summary[scene]={'pins':pins,'execution_order':order_by_run,'raw_runs':runs,'operator_decoding_key':assigned,
                'controllable_stability':{'all_completed':True,'telemetry_equivalent':same_trace,
                    'art_pixels_equivalent':same_pixels,'native_goal_observed':playable,
                    'warnings_by_arm':{k:sum(r['warning_occurrences'] for r in v) for k,v in runs.items()}},
                'median_run_p95_ns':{k:median(r['steady_percentiles']['p95_ns'] for r in v) for k,v in runs.items()},
                'runtime_cpu_ns':{k:sum(r['process']['cpu_user_ns']+r['process']['cpu_system_ns'] for r in v) for k,v in runs.items()}}
    blind['rubric.json']=encode({'schema':'mossrail.blind-card/v1','cards':sorted(mapping),
        'art_scale':'1–5: evaluate silhouettes, readability, hierarchy and style.',
        'enjoyment_scale':'1–5 after comparable hands-on play; do not infer enjoyment from still images.',
        'limitations':'Cards are for art. This packet does not supply a playable blind build; enjoyment is not tested by inspecting cards.'})
    files['blind-art-packet.zip']=zip_result(blind)
    review=evaluations(w,cfg['review'],mapping) if cfg['review'] else None
    all_equal=all(q['controllable_stability']['telemetry_equivalent'] and
                  q['controllable_stability']['art_pixels_equivalent'] and q['controllable_stability']['native_goal_observed'] for q in summary.values())
    return {'schema':'mossrail.studio-certification/v1','local_controlled_gate':all_equal,
            'reference_build_sha256':digest(reference),'candidate_build_sha256':digest(ENGINE),
            'scenes':summary,'reviewer_card_mapping':mapping,
            'subjective_assessment':{'available':review is not None,'scores':review,
              'operator_supplied_receipt':review is not None,'scope':'No inference from automation or visual similarity.'},
            'agent_resources':resources,'external_certification':False,
            'method':'Identical project/input pins within arm pairs, alternating order, same local OS/build runtime privileges. Discard first 10 frames from percentiles.',
            'limitations':['The reference renderer was rebuilt locally; no external studio comparison.',
                          'Costs, tokens and human interventions in a real production workflow require separate receipts.',
                          'Raw frame times are environment-dependent; pixel equivalence is not artistic merit or fun.']},files
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--plan',required=True)
    p.add_argument('--reference-engine',type=Path,required=True);p.add_argument('--reference-sha256',required=True)
    p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        ref=a.reference_engine.absolute()
        need(ref.is_file() and ref.resolve()==ref and digest(ref)==a.reference_sha256 and digest(ENGINE)!=a.reference_sha256,
             'Reference must be a distinct trusted pinned native build.')
        candidate=digest(ENGINE)
        with Workspace(ROOT,ENGINE,read_only=True) as ws:r,files=run(ws,decode(ws.read(a.plan,65536)[0]),ref)
        need(candidate==digest(ENGINE) and digest(ref)==a.reference_sha256,'A benchmark binary changed during the run.')
        sys.stdout.buffer.write(zip_result({**files,'report.json':encode(r)}) if a.zip else encode(r))
        return 0 if r['local_controlled_gate'] else 3
    except (Fault,ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError) as e:
        p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
