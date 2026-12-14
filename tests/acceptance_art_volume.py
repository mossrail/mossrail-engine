import argparse,hashlib,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
neutral={'area':[.9,1.1],'torso':[.9,1.1]}
job={'asset':'volume-control','segments':[{'id':'torso','a':'hip','b':'shoulder'}],
'poses':{'neutral':{'limits':neutral},'anticipation':{'reason':'Deliberate crouch before lunge','limits':{'area':[.85,1.15],'torso':[.6,1]}},'impact':{'reason':'Deliberate stretch at contact','limits':{'area':[.8,1.25],'torso':[.95,1.4]}}},'frames':[]}
with tempfile.TemporaryDirectory() as d:
    root=Path(d)
    for i,(w,h,l,pose) in enumerate([(8,10,6,'neutral'),(10,8,4,'anticipation'),(6,14,8,'impact'),(5,8,3,'neutral')]):
        mat=np.zeros((24,24,4),np.uint8);mat[3:3+h,5:5+w]=[100,80,60,255]
        f=root/f'{i}.png';Image.fromarray(mat).save(f)
        job['frames'].append({'path':f.name,'sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'pose':pose,'landmarks':{'hip':[6,3+l],'shoulder':[6,3]}})
    spec=root/'job.json';spec.write_text(json.dumps(job));o=root/'review.zip'
    cmd=[sys.executable,str(ROOT/'tools/mossrail_art_volume.py'),str(spec),str(o)]
    subprocess.run(cmd,check=True)
    with zipfile.ZipFile(o) as z:
        r=json.loads(z.read('report.json'));assert z.read('preview.png').startswith(b'\x89PNG')
    assert {(v['frame'],v['metric']) for v in r['violations']}=={(3,'area'),(3,'torso')}
    job['poses']['impact'].pop('reason');spec.write_text(json.dumps(job));cmd[-1]=str(root/'invalid.zip')
    bad=subprocess.run(cmd,capture_output=True,text=True);assert bad.returncode==2 and 'rationale' in bad.stderr
    assert all(hashlib.sha256((root/q['path']).read_bytes()).hexdigest()==q['sha256'] for q in job['frames'])
e={'section':178,'baselines':[r['rows'][0]],'accepted_poses':r['rows'][1:3],'detected':r['violations'],'missing_art_rationale_rejected':True}
a.evidence.write_text(json.dumps(e,indent=2)+'\n')
