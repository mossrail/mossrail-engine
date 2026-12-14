import argparse,json,math,subprocess,sys,tempfile,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_perspective import review
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
base=dict(size=[100,100],edges=[['ground','right'],['ground','depth']],ground_planes={'floor':{'origin':[0,0,0],'normal':[0,0,1]}},
          contacts=[{'point':'ground','plane':'floor'}])
modes={
 'top-down':({'focus':[0,0,0],'pixels_per_unit':10},[[50,50],[60,50],[50,40]]),
 'isometric':({'focus':[0,0,0],'pixels_per_unit':10,'towards_eye':[1,-1,1]},
              [[50,50],[50+10/math.sqrt(2),50+10/math.sqrt(6)],[50+10/math.sqrt(2),50-10/math.sqrt(6)]]),
 'hybrid-orthographic':({'focus':[0,0,0],'pixels_per_unit':10,'towards_eye':[0,-3,4]},[[50,50],[60,50],[50,42]]),
 'hybrid-perspective':({'eye':[0,-3,0],'focus':[0,0,0],'focal_px':30},[[50,50],[60,50],[50,50]])}
passed=[]
for kind,(camera,screen) in modes.items():
    worlds=([0,0,0],[1,0,0],[0,1,0])
    if kind=='hybrid-perspective':worlds=([0,0,0],[1,0,0],[0,1,1]);screen[-1]=[50,42.5]
    points={k:{'world':world,'screen':pixels} for k,world,pixels in zip(('ground','right','depth'),worlds,screen)}
    j=dict(base,points=points,camera=dict(camera,model=kind));assert review(j)['status']=='consistent',(kind,review(j))
    passed.append(kind)
j['points']['right']['screen']=[60,56];j['points']['ground']['world']=[0,0,.40]
assert review(j)['status']=='review' and review(j)['ground_contacts'][0]['violation']
with tempfile.TemporaryDirectory() as t:
    d=Path(t);q=d/'cam.json';q.write_text(json.dumps(j));o=d/'proof.zip'
    subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_perspective.py'),str(q),str(o)],check=True,capture_output=True)
    with zipfile.ZipFile(o) as z:assert json.loads(z.read('report.json'))['status']=='review' and z.read('preview.png')
r={'section':166,'independent_known_projections':passed,'foot_plane_violation_detected':True,
   'edge_angular_violation_detected':any(x['violation'] for x in review(j)['edge_alignment'])}
a.evidence.write_text(json.dumps(r,indent=2)+'\n');print(r)
