"""One two-branch literary fixture, native locales, and contradiction probes."""
import json,sys,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; D='fixtures/studio-grade/narrative/'
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_studio_narrative_validate import validate
d=json.loads(subprocess.check_output([sys.executable,'tools/mossrail_studio_narrative.py','--bible',D+'rain-bible.json','--plan',D+'rain-paths.json'],cwd=ROOT,timeout=14))
a,b=d['paths']['alerta-discreto'],d['paths']['confianca-cautelosa']
assert d['validation']['passed'] and len(d['validation']['reachable_choices'])==3
assert a['finished'] and b['finished'] and a['arcs']==['alerta-discreto'] and b['arcs']==['confianca-cautelosa']
assert a['consequences']['shared'] and not a['consequences']['kept_private']
assert b['consequences']['kept_private'] and not b['consequences']['shared']
assert a['path'][0]['known_before']==[] and a['path'][1]['known_before']==['degraus-alagados']
assert 'portão leste' in d['localization']['native_opening']['pt-BR'] and 'east gate' in d['localization']['native_opening']['en']
f=json.loads((ROOT/D/'rain-bible.json').read_text())
f['nodes']['bilhete']['choices'][0]['set']['kept_private']=True
neg=validate(f)
assert any(q['code']=='flag-contradiction' for q in neg['diagnostics'])
f['timeline'][-1]['tick']=12
bad=validate(f)
assert {q['code'] for q in bad['diagnostics']}>={'timeline-order','choice-time-reversal'}
d['negative_witnesses']={'flags':neg['diagnostics'],'chronology':bad['diagnostics']}
print(json.dumps(d,ensure_ascii=False,indent=2))
