import argparse,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_anatomy import verify,sha,canonical
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
profile={'species':'cat-hero','version':1,'landmarks':['neck','hip','paw','fore','tail'],'basis':'torso',
         'occlusion_possible':['tail'],'stylization_allowed':['forelimb'],
         'bones':[{'id':'torso','a':'neck','b':'hip','ratio':[.99,1.01]},{'id':'forelimb','a':'fore','b':'paw','ratio':[.3,.6]},
                  {'id':'tail-length','a':'hip','b':'tail','ratio':[.3,.9]}],
         'angles':[{'id':'shoulder','a':'neck','joint':'fore','b':'paw','degrees':[65,120]}]}
q={'profile_revision':sha(canonical(profile)),'asset':'onca',
   'observations':[{'id':k,'at':v} for k,v in zip(profile['landmarks'],[[20,30],[40,30],[15,40],[15,30],[53,31]])]}
ok=verify(profile,q);assert ok['status']=='anatomy-consistent'
bad=dict(q,observations=[r for r in q['observations'] if r['id']!='tail']+[{'id':'paw','at':[25,42]}])
assert {x['kind'] for x in verify(profile,bad)['findings']}=={'duplicated','missing'}
uncertain=dict(q,observations=[dict(r,state='ambiguous') if r['id']=='tail' else r for r in q['observations']])
assert verify(profile,uncertain)['external_review_recommended']
styled=dict(q,observations=[dict(r,at=[15,47]) if r['id']=='paw' else r for r in q['observations']])
assert verify(profile,styled)['status']=='review'
styled['stylization']={'forelimb':{'ratio':[.3,.9],'reason':'approved long-limbed variant'}}
assert verify(profile,styled)['status']=='anatomy-consistent'
with tempfile.TemporaryDirectory() as t:
    d=Path(t);s=d/'species.json';s.write_text(json.dumps(profile));j=d/'job.json';j.write_text(json.dumps(bad));o=d/'witness.zip'
    subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_anatomy.py'),str(s),str(j),str(o)],check=True,capture_output=True)
    with zipfile.ZipFile(o) as z:assert len(json.loads(z.read('report.json'))['findings'])==2
r={'section':169,'valid_pose_passed':True,'missing_and_duplicate_detected':True,'stylized_proportions_require_explicit_override':True,
   'ambiguous_routes_to_review':True,'joint_angle_checked':ok['joint_measurements'][0]['degrees']}
a.evidence.write_text(json.dumps(r,indent=2)+'\n');print(r)
