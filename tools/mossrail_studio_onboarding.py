"""Contextual first-run flow over authoritative native replay and save/resume."""
import argparse,subprocess,tempfile
from pathlib import Path
from mossrail_document import Workspace,Fault,decode,encode,sha
from mossrail_studio_art_bible import require,keys,integer
from mossrail_studio_onboarding_state import initial,step,save,resume
ROOT=Path(__file__).resolve().parents[1]
def replay(w,p,name,project,keys_at,ticks,save_root=None,resuming=False):
    inp=p/(name+'.json');inp.write_bytes(encode({'events':keys_at}))
    out=p/name
    cmd=[str(w.engine),'--project',str(w.path/project),'--headless','1','--frames',str(ticks),'--input',str(inp),'--out',str(out)]
    if save_root is not None:
        cmd+=['--save-root',str(save_root),'--save-slot','primeira-ronda']
        if resuming:cmd+=['--resume','1']
    r=subprocess.run(cmd,cwd=w.path,stdin=subprocess.DEVNULL,capture_output=True,timeout=18,check=True)
    telemetry=decode((out/'telemetry.json').read_bytes())
    return telemetry
def split(events,start,end):
    prev=[]
    for e in events:
        if e['frame']>start:break
        prev=e['keys']
    return [{'frame':0,'keys':prev},*[{'frame':a['frame']-start,'keys':a['keys']} for a in events if start<a['frame']<end]]
def observe(plan,state,events,trace,prior,last,end):
    current={e['frame']:e['keys'] for e in events};held=[]
    allowed={k['event'] for k in plan['gates']}
    cues=[]
    first=None
    for r in trace:
        t=r['frame'];begin=held;held=current.get(t,held)
        p=next(e for e in r['entities'] if e['id']=='player')['pivot']
        native=[q['type'] for q in r['events']]
        event=next((e for e in native if e in allowed),None)
        if event is None and state['next_gate']==0 and first is None and p!=prior and 'move-observed' in allowed:
            event='move-observed';first=t
        row=step(plan,state,{'tick':t,'event':event});state=row['state']
        cues.extend({'tick':t,**x} for x in row['cues'])
        if 'interact' in held and 'interact' not in begin and not set(native)&{'interact','dialogue_end','dialogue_advance'}:
            cues.append({'tick':t,'kind':'context-error','reason':'no-interaction-observed','text':'Aproxime-se do guardião para falar.'})
        prior=p
    return state,cues,prior
def run(w,d):
    require(keys(d,('project','input','gate_plan','settings','split','ticks','idle_ticks','hint_text')) and
            integer(d['split'],12,180) and integer(d['ticks'],d['split']+1,240)
            and integer(d['idle_ticks'],5,60),'Invalid first-session plan.')
    project=decode(w.read(d['project'],256*1024)[0]);raw=decode(w.read(d['input'],256*1024)[0])['events'];gate=d['gate_plan']
    start=project['player']['at'];a_state=initial(gate,d['settings'])
    with tempfile.TemporaryDirectory(prefix='studio-onboarding-') as tmp:
        p=Path(tmp);s=p/'save';s.mkdir()
        early=replay(w,p,'early',d['project'],split(raw,0,d['split']),d['split'],s)
        prepared,cues,last=observe(gate,a_state,raw,early['frames'],start,0,d['split'])
        sealed=save(gate,prepared);restored=resume(gate,sealed)
        require(restored==prepared,'Pure tutorial save and resume diverged.')
        late=replay(w,p,'late',d['project'],split(raw,d['split'],d['ticks']),d['ticks']-d['split'],s,True)
        require(late['start_frame']==d['split'] and late['restored_from']=='primary','Native continuation did not restore the correct frame.')
        final,tail,_=observe(gate,restored,raw,late['frames'],last,d['split'],d['ticks'])
        quiet=[{'frame':0,'keys':[]}]
        idle=replay(w,p,'idle',d['project'],quiet,d['idle_ticks'])
        not_completed,idle_cues,_=observe(gate,initial(gate,{**d['settings'],'assist':False}),quiet,idle['frames'],start,0,d['idle_ticks'])
    frames=early['frames']+late['frames']
    vocab=d['hint_text']
    require(type(vocab) is dict and {g['hint'] for g in gate['gates']}<=vocab.keys(),'Missing human-facing hint copy.')
    for cue in cues+tail+idle_cues:
        if cue.get('id') in vocab and cue.get('caption'):
            cue['text']=vocab[cue['id']]
    events=[{'tick':f['frame'],'event':e['type']} for f in frames for e in f['events'] if e['type'] in ('interact','goal','dialogue_end')]
    goal=[e['tick'] for e in events if e['event']=='goal'];interactions=[e['tick'] for e in events if e['event']=='interact']
    return {'schema':'mossrail.studio-first-session/v1','plan':gate,'settings':d['settings'],'save':sealed,
            'resumed_native_frame':late['start_frame'],'native_from':late['restored_from'],
            'final_state':final,'first_context_action_tick':interactions[0] if interactions else None,'goal_ticks':goal,
            'actions':events,'directed_cues':cues+tail,'idle_probe':{'state':not_completed,'cues':idle_cues,
            'observed_ticks':d['idle_ticks'],'classification':'scripted-censoring-not-player-abandonment'},
            'telemetry_sha256':sha(encode(frames)),
            'scope':'Scripted naïve input and actual native resume; objective comprehension is an observable proxy, not human usability.'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',required=True);o=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:r=run(w,decode(w.read(o.job,128*1024)[0]))
        print(encode(r).decode(),end='')
    except (Fault,OSError,ValueError,subprocess.SubprocessError) as e:p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())
if __name__=='__main__':main()
