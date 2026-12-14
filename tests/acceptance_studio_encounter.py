"""One small matched boss arena matrix with two reaction budgets and seeds."""
import json,sys,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
d=json.loads(subprocess.check_output([sys.executable,'tools/mossrail_studio_encounter.py','--job','fixtures/studio-grade/encounter/thorn-warden.json'],cwd=ROOT,timeout=15))
r=d['analysis']; assert len(r['runs'])==16 and r['ok'] and len(d['design']['phases'])==2
groups={(q['difficulty'],q['seed'],q['strategy']):q for q in r['runs']}
for lvl in ('normal','expert'):
    for seed in (11,33):
        base=groups[lvl,seed,'unguarded']; versions=[groups[lvl,seed,x] for x in ('steady-block','early-dodge','precise-parry')]
        assert base['damage_in']['life']>60 and all(q['controlled_scenario_sha256']==base['controlled_scenario_sha256'] for q in versions)
        assert all(q['lead_requirement_met'] for q in base['threats'])
        assert all(any(v['threats'][i]['proven_counters']>0 for v in versions) for i in range(3))
        assert min(v['damage_in']['life'] for v in versions)<base['damage_in']['life']
assert any(e['type']=='heal_tone' for x in d['replays'].values() for f in x['feedback']['frames'] for e in f['events'])
assert all(q.get('source_pin_matched',q.get('scenario_bytes_checked')) for q in r['runs'])
print(json.dumps(d,ensure_ascii=False,indent=2))
