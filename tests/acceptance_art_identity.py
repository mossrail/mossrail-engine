import argparse,json,subprocess,sys,tempfile,zipfile
from collections import Counter
from pathlib import Path
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_identity import run,sha,canonical
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
source=ROOT/'demos/portable/ronda-neon-gerador/art/game/viajante.png';image=np.array(Image.open(source).convert('RGBA'))
pal=Counter(tuple(c) for c in image[10:22,6:13].reshape(-1,4) if c[3]==255)
chosen=[c for c,_ in pal.most_common(8)];count=sum(pal[c] for c in chosen)
with tempfile.TemporaryDirectory() as t:
    w=Path(t)
    def save(p,a,pivot):
        f=w/p;Image.fromarray(a).save(f);return {'path':p,'sha256':sha(f.read_bytes()),'pivot':pivot}
    pivot=[7,29];R=save('idle.png',image,pivot)
    walk=image.copy();walk[24:29]=np.roll(walk[24:29],1,axis=1);W=save('walk.png',walk,pivot)
    B=np.zeros((36,20,4),np.uint8);B[3:33,4:18]=walk;G=save('shift.png',B,[11,32])
    c=B.copy();S=c[13:25,10:17];mask=np.logical_or.reduce([np.all(S==v,axis=2) for v in chosen]);S[mask,:3]=[0,0,0];F=save('changed.png',c,[11,32])
    m={'id':'satchel-annotation','kind':'accessory','rect':[15,13,7,12],'colors':[bytes(c).hex() for c in chosen],'min_fraction':.8}
    d={'id':'ronda','version':1,'canvas_size':[32,40],'anchor':[16,32],
       'references':{'south':{'idle':dict(R,markers=[m]),'walk':dict(W,markers=[m])}}}
    j={'identity_revision':sha(canonical(d)),'direction':'south','pose':'walk','candidate':G}
    ok,_=run(w,d,j);assert ok['status']=='consistent-with-reference' and ok['silhouette_iou']==1
    fail,b=run(w,d,dict(j,candidate=F));assert fail['status']=='review' and fail['silhouette_iou']==1 and fail['markers'][0]['lost']
    x=w/'identity.json';x.write_text(json.dumps(d));y=w/'job.json';y.write_text(json.dumps(dict(j,candidate=F)));out=w/'proof.zip'
    subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_identity.py'),str(x),str(y),str(out)],check=True,capture_output=True)
    with zipfile.ZipFile(out) as z:assert json.loads(z.read('report.json'))['markers'][0]['reference_pixels']==count
r={'section':168,'existing_imagegen_source_sha256':sha(source.read_bytes()),'pose_specific_reference':True,
   'translated_valid_pose_iou':1.,'changed_accessory_detected_with_identical_silhouette':True,'marker_pixels_in_reference':count}
a.evidence.write_text(json.dumps(r,indent=2)+'\n');print(r)
