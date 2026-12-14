"""Check partitioned profile evidence and a failed run's exact native replay."""
import argparse,hashlib,io,json,subprocess,sys,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path);a=p.parse_args()
    out=subprocess.run([sys.executable,'tools/mossrail_studio_playtest.py','--job',
                        'fixtures/studio-grade/playtest/ronda-profiles.json','--zip'],
                       cwd=ROOT,check=True,capture_output=True,timeout=45).stdout
    z=zipfile.ZipFile(io.BytesIO(out));assert z.testzip() is None
    r=json.loads(z.read('review.json'));c=r['profiles'];rep=r['failure_reproduction']
    assert c['route']['goals']==1 and c['route']['median_goal_frame_if_reached']==178
    assert c['seeded']['no_goal_by_horizon']==3 and c['adversarial']['goals']==0
    assert c['search']['runs']==6 and c['search']['goals']==5
    assert len({tuple(s['end_pos']) for s in r['sessions'] if s['profile']=='search'})>=4
    assert c['search']['median_goal_frame_if_reached']==178
    assert rep['driver_seed']==7
    for ext in ('input.json','telemetry.json'):
        assert z.read('sessions/'+rep['reference']+'.'+ext)==z.read('sessions/'+rep['replay']+'.'+ext)
    for s in r['sessions']:
        assert sum(n for _,_,n in s['heatmap'])==s['frames']==200 and s['engine_seed']==73
        assert hashlib.sha256(z.read('sessions/'+s['id']+'.telemetry.json')).hexdigest()==s['telemetry_sha256']
    assert r['sessions'][-1]['longest_blocked_streak_frames']==32 and 'subjective' in r['interpretation']
    assert not r['human_observations']['available'] and b'<svg' in z.read('occupancy.svg')
    if a.evidence:
        a.evidence.mkdir(parents=True,exist_ok=True)
        (a.evidence/'ronda-playtest.zip').write_bytes(out)
        (a.evidence/'occupancy.svg').write_bytes(z.read('occupancy.svg'))
    print(json.dumps({'verified':True,'native_trials':len(r['sessions']),'search_success':5,
                      'search_total':6,'rule_goal_tick':178,'adversarial_blocked_ticks':32,
                      'reproduced_failure':rep,'human_sessions':0}))
if __name__=='__main__':main()
