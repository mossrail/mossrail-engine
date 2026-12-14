import argparse,copy,hashlib,json,sys,tempfile,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_motion_weight import run,evaluate
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
img=np.zeros((24,24,4),np.uint8);img[3:16,7:15]=[32,96,145,255]
def frame(x,L,R,phase=None):
    return {'world':[x,0],'pivot':[10,16],'ms':80,'feet':{k:{'px':[10+v[1]-x,16],'state':v[0]} for k,v in zip(('left','right'),(L,R))},'phase':phase,'ground_y':0}
j=[frame(0,('plant',0),('swing',0)),frame(2,('plant',0),('swing',2)),frame(4,('swing',4),('plant',4)),frame(6,('swing',6),('plant',4)),frame(8,('plant',8),('swing',8))]
with tempfile.TemporaryDirectory() as d:
    root=Path(d); src=root/'actor.png';Image.fromarray(img).save(src); pin=hashlib.sha256(src.read_bytes()).hexdigest()
    for q in j:q.update(path=src.name,sha256=pin)
    walk=dict(mode='walk',frames=j,cycle_displacement=[8,0],asset='walk-fixture')
    job=root/'job.json';job.write_text(json.dumps(walk));out=root/'review.zip';r=run(job,out);assert not r['issues'],r
    with zipfile.ZipFile(out) as z:assert set(z.namelist())=={'report.json','preview.png'}
bad=copy.deepcopy(walk);bad['frames'][1]['feet']['left']['px'][0]+=3
rw=evaluate([img]*5,bad);assert [(v['kind'],v['px']) for v in rw['issues']]==[('foot-slide',3)]
j=[frame(x,('swing',x),('swing',x),p) for x,p in zip([0,-2,4,2,0],['ready','anticipation','impact','recovery','ready'])]
atk=dict(mode='attack',frames=j,axis=[1,0],timing_limits={k:[60,100] for k in ('anticipation_ms','impact_ms','recovery_ms')})
ra=evaluate([img]*5,atk);assert not ra['issues'],ra
j[1]['world'][0]=0;bad=evaluate([img]*5,atk);assert bad['issues'][0]['kind']=='weak-anticipation'
a.evidence.write_text(json.dumps({'section':179,'valid_walk':r['timing'],'walk_fault':rw['issues'],'valid_attack':ra['timing'],'attack_fault':bad['issues'],'max_attack_speed_px_s':max(t['velocity_px_s'][0] for t in ra['frames'][1:])},indent=2)+'\n')
