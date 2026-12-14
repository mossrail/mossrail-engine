import argparse,io,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_silhouette import measure,sha,aligned
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
base=ROOT/'demos/portable/ronda-neon-gerador/art/game'
guard_source=base/'guardiao.png';raw=guard_source.read_bytes();guard=aligned(np.asarray(Image.open(guard_source).convert('RGBA')),[7,29],32,36,[16,32])
pr=ROOT/'docs/evidence/studio-123-animation/ronda-animation.zip'
with zipfile.ZipFile(pr) as z:
    blob=z.read('animation.apng')
frames=[]
with Image.open(io.BytesIO(blob)) as im:
    for f in range(im.n_frames):
        im.seek(f);r=im.convert('RGBA')
        r=r.crop(r.getchannel('A').getbbox())
        r=r.resize((max(1,round(r.width*29/r.height)),29),Image.Resampling.NEAREST)
        assert r.width<=30
        frames.append(np.asarray(r))
w=[]
limits=[]
bg=['101b2aff','ebe7d9ff','305650ff']
for im in frames:
    A=aligned(im,[im.shape[1]//2,im.shape[0]-1],32,36,[16,32])
    report,m,n,v=measure(A,guard,bg)
    limits.append(report['dissimilarity'])
    assert report['verdict']=='silhouette-distinct-at-profile'
    assert measure(A,A,bg)[0]['verdict']=='too-similar-at-profile'
    assert report['background_checks'][0]!=report['background_checks'][1]
with tempfile.TemporaryDirectory() as t:
    d=Path(t);f=d/'action.png';g=d/'guard.png'
    Image.fromarray(frames[3]).save(f);g.write_bytes(raw)
    r={'size':[32,36],'anchor':[16,32],'backgrounds':bg,
       'left':{'id':'courier','path':f.name,'sha256':sha(f.read_bytes()),'pivot':[frames[3].shape[1]//2,frames[3].shape[0]-1]},
       'right':{'id':'guard','path':g.name,'sha256':sha(raw),'pivot':[7,29]}}
    j=d/'job.json';j.write_text(json.dumps(r));out=d/'proof.zip'
    subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_silhouette.py'),str(j),str(out)],check=True,capture_output=True)
    with zipfile.ZipFile(out) as z:
        assert json.loads(z.read('report.json'))['verdict']=='silhouette-distinct-at-profile'
        assert Image.open(io.BytesIO(z.read('left-mask.png'))).size==(32,36)
e={'section':170,'existing_imagegen_action_frames':len(frames),'backgrounds':len(bg),'min_silhouette_dissimilarity':min(limits),
   'same_shape_control_rejected':True,'guard_sha256':sha(raw),'source_animation_sha256':sha(blob)}
a.evidence.write_text(json.dumps(e,indent=2)+'\n');print(e)
