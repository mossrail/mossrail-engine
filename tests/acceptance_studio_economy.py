"""Single progression run, 128 tiny design samples, native reward reference."""
import json,sys,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
J='fixtures/studio-grade/economy/relay-economy.json'
d=json.loads(subprocess.check_output([sys.executable,'tools/mossrail_studio_economy.py','--job',J],cwd=ROOT,timeout=18))
p=d['economy_probe'];assert p['attempts'][0]['craft']=='insufficient' and p['attempts'][-1]['status']=='duplicate'
assert p['unlock_tick']==240 and p['inventory']['relay-kit']==1 and p['next_tier']==3
assert p['wallet']==1+p['coin_received']-p['coin_spent'] and p['coin_spent']==16
assert len([x for x in p['ledger'] if x['action']=='craft'])==1 and set(p['rarities'])=={'rare','common'}
assert len({x['tier_used'] for x in p['attempts'] if 'tier_used' in x})>=3
a=d['matched_monte_carlo'];assert a['simulations']==128 and a['seed_count']==64
s=a['strategies']
assert all(0<q['statuses']['completed']<64 and q['statuses']['censored'] for q in s.values())
assert s['careful']['completed_tick']['p50']!=s['rushing']['completed_tick']['p50']
assert d['progression_runtime']['result']['xp']==30 and d['progression_runtime']['rules']['phase']=='won'
assert [x['signals'][0].get('id') for x in d['progression_runtime']['signals'] if x['signals'][0]['type']=='progression_grant']==['briefing','arrival']
print(json.dumps(d,ensure_ascii=False,indent=2))
