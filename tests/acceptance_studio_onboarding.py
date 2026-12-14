"""One scripted naïve session, native mid-dialogue resume, and idle contrast."""
import json,sys,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
J='fixtures/studio-grade/onboarding/ronda-first-session.json'
x=json.loads(subprocess.check_output([sys.executable,'tools/mossrail_studio_onboarding.py','--job',J],cwd=ROOT,timeout=18))
assert x['resumed_native_frame']==95 and x['native_from']=='primary'
assert x['goal_ticks']==[188] and x['first_context_action_tick']==29
assert [e['event'] for e in x['actions']]==['interact','dialogue_end','goal']
assert x['final_state']['complete'] and x['final_state']['next_gate']==4
c=x['directed_cues'];assert c[0]['kind']=='context-error'
assert [q['tick'] for q in c if q['kind']=='success' and q['id']=='gate-passed']==[10,29,98,188]
assert any(q['kind']=='assist' for q in c) and any(q['kind']=='hint' and q['caption'] and q['reduced_motion'] and q['text'] for q in c)
assert not x['idle_probe']['state']['complete']
assert {q['kind'] for q in x['idle_probe']['cues']}=={'hint'}
print(json.dumps(x,ensure_ascii=False,indent=2))
