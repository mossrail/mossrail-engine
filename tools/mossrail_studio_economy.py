"""Run full crafting probes and a matched-seed economy sample."""
import argparse,subprocess,hashlib
from pathlib import Path
from mossrail_document import Workspace,Fault,decode,encode,sha
from mossrail_studio_art_bible import require,keys,integer
from mossrail_studio_economy_run import simulate
from mossrail_studio_economy_sample import sample
ROOT=Path(__file__).resolve().parents[1]
def roll(seed,tick):
    return int.from_bytes(hashlib.sha256(f'mossrail-progress-win:{seed}:{tick}'.encode()).digest()[:8],'big')%1000000
def native(w,p):
    require(keys(p,('profile','project','input','ticks')) and integer(p['ticks'],1,240),'Invalid native progression probe.')
    for k in ('profile','project','input'):w.read(p[k],256*1024)
    raw=subprocess.run([str(w.engine),'gameplay-framework','run',p['profile'],'--project',p['project'],'--frames',
                        str(p['ticks']),'--input',p['input']],cwd=w.path,stdin=subprocess.DEVNULL,capture_output=True,check=True,timeout=12).stdout
    d=decode(raw)
    return {'native_sha256':sha(raw),'result':d['progression'],'rules':d['rules'],
            'signals':[{'frame':e['frame'],'signals':e['progression']['signals']} for e in d['events'] if e['progression']['signals']]}
def run(w,d):
    require(keys(d,('economy','probe','policies','sample_count','native')) and integer(d['sample_count'],12,128),'Invalid paired economy jobs.')
    spec=d['economy'];probe=simulate(spec,d['probe'],17)
    def one(seed,strategy):
        p=d['policies'][strategy]
        require(keys(p,('win_ppm','rounds','ticks','xp','coin','tier_bias_ppm')) and integer(p['win_ppm'],0,1000000)
                and integer(p['rounds'],2,32) and integer(p['tier_bias_ppm'],0,150000),'Invalid simulated policy.')
        trace=[]
        result=None
        first_tier=spec['adaptive']['initial'] if spec['adaptive'] else 0
        tier=first_tier
        for n in range(p['rounds']):
            chance=max(0,min(1000000,p['win_ppm']-p['tier_bias_ppm']*(tier-first_tier)))
            trace.append({'id':f'job-{n}','won':roll(seed,n)<chance,'ticks':p['ticks'],
                          'xp':p['xp'],'coin':p['coin'],'craft':spec['unlock']['recipe']})
            result=simulate(spec,trace,seed)
            tier=result['next_tier'] if result['next_tier'] is not None else first_tier
        finish=result['unlock_tick']
        return {'status':'completed' if finish is not None else 'censored',
                'tick':finish if finish is not None else result['elapsed_ticks'],
                'wallet_start':spec['initial_coin'],'wallet_end':result['wallet'],
                'sources':result['coin_received'],'sinks':result['coin_spent'],'xp':result['xp']}
    monte=sample(one,seeds=list(range(d['sample_count'])),strategies=list(d['policies']))
    return {'schema':'mossrail.studio-economy/v1','economy_probe':probe,'matched_monte_carlo':monte,
            'progression_runtime':native(w,d['native']),'adaptive_inputs_by_policy':d['policies'],'scope':'Offline design test, authored rates, no real user telemetry or pricing market.'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',required=True);a=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:d=run(w,decode(w.read(a.job,128*1024)[0]))
        print(encode(d).decode(),end='')
    except (Fault,OSError,ValueError,subprocess.SubprocessError) as e:p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())
if __name__=='__main__':main()
