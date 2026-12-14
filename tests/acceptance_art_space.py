import argparse,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_space import evaluate,sha
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
v=np.zeros((30,40),bool);solid=v.copy();ids=np.zeros((30,40),np.uint8)
v[2:5,2:9]=True;v[22:24,27:30]=True;ids[2:5,2:9]=1;ids[22:24,27:30]=2
solid[:14,20]=True;solid[15:,20]=True
d={'asset':'corridor','reservations':[{'id':'hud','kind':'ui','box':[0,0,15,8],'max_occupancy':0},
    {'id':'cross','kind':'walk','box':[18,13,5,3],'max_occupancy':.1}],
    'routes':[{'id':'point','from':[3,14],'to':[37,14],'radius':0},{'id':'body','from':[3,14],'to':[37,14],'radius':1}]}
s=evaluate(v,solid,ids,d)
assert [x['status'] for x in s['routes']]==['open','blocked']
assert all(x['violates'] for x in s['reservations']) and s['group_spacing'][0]['gap_center_px']>20
solid[13:16,20]=False;z=evaluate(v,solid,ids,d);assert z['routes'][1]['status']=='open' and not z['reservations'][1]['violates']
with tempfile.TemporaryDirectory() as t:
    root=Path(t)
    for key,img in [('visual',v.astype(np.uint8)*255),('collision',solid.astype(np.uint8)*255),('groups',ids)]:
        p=root/(key+'.png');Image.fromarray(img).save(p);d[key]={'path':p.name,'sha256':sha(p.read_bytes())}
    j=root/'job.json';j.write_text(json.dumps(d));out=root/'witness.zip'
    subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_space.py'),str(j),str(out)],check=True,capture_output=True)
    with zipfile.ZipFile(out) as z:assert json.loads(z.read('report.json'))['reservations'][0]['violates']
e={'section':176,'ui_overlap_detected':True,'point_path_open_but_body_blocked':True,'widened_route_restored':True,
        'separate_visual_and_collision_masks':True,'spacing_in_pixels':s['group_spacing'][0]['gap_center_px']}
a.evidence.write_text(json.dumps(e,indent=2)+'\n');print(e)
