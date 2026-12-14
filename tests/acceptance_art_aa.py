import argparse,hashlib,io,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_aa import analyze,propose
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
d=np.zeros((14,14,4),np.uint8);color=[94,107,230,255]
for y in range(2,11):d[y,1:y]=color
mask=np.zeros(d.shape[:2],bool);mask[5,5]=1
profile={'allow_manual':True,'alpha_levels':[128]}
assert not analyze(d,profile,mask)
u,ops=propose(d,profile,mask,[{'xy':[5,5],'rgba':[94,107,230,128]}])
assert len(ops)==1 and analyze(u,profile,mask)[0]['approved']
u[6,6]=[94,107,230,107];u[6,2]=[94,107,230,128]
r={tuple(x['xy']):x for x in analyze(u,profile,mask)}
assert r[(6,6)]['reason']=='outside-ramp' and r[(2,6)]['reason']=='not-on-edge'
assert not analyze(u,{'allow_manual':False,'alpha_levels':[128]},mask)[0]['approved']
b=np.zeros((14,14,4),np.uint8);b[:]=[0,0,0,255]
left=[33,45,68,255];mid=[108,112,190,255];right=[231,216,255,255]
b[7,6:9]=[left,mid,right];m=np.zeros((14,14),bool);m[7,7]=1
assert analyze(b,{'allow_manual':True,'ramps':[[left,mid,right]]},m)[0]['approved']
with tempfile.TemporaryDirectory() as temp:
 t=Path(temp);s=t/'source.png';m=t/'protection.png';Image.fromarray(d).save(s);Image.fromarray(mask.astype(np.uint8)*255).save(m)
 digest=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
 job=t/'job.json';job.write_text(json.dumps({'asset':'hero','expect':digest(s),'profile':profile,
  'approved':{'path':m.name,'sha256':digest(m)},'edits':[{'xy':[5,5],'rgba':[94,107,230,128]}]}))
 z=t/'candidate.zip';cmd=[sys.executable,str(ROOT/'tools/mossrail_art_aa.py')]
 subprocess.run([*cmd,'propose',str(s),str(job),str(z)],check=True,capture_output=True)
 patch=t/'patch.json'
 with zipfile.ZipFile(z) as f:patch.write_bytes(f.read('report.json'))
 out=t/'applied.zip';subprocess.run([*cmd,'apply',str(s),str(patch),str(out)],check=True,capture_output=True)
 tmp=t/'after.png'
 with zipfile.ZipFile(out) as f:tmp.write_bytes(f.read('result.png'))
 undo=t/'undo.zip';subprocess.run([*cmd,'undo',str(tmp),str(patch),str(undo)],check=True,capture_output=True)
 with zipfile.ZipFile(undo) as f:assert np.array_equal(np.asarray(Image.open(io.BytesIO(f.read('result.png')))),d)
 r={'section':159,'no_aa_diagonal_clean':True,'approved_alpha_diagonal':True,'opaque_ramp_approved':True,
    'off_ramp_interior_cases_rejected':2,'strict_profile_refused':True,'undo_exact':True}
 a.evidence.write_text(json.dumps(r,indent=2)+'\n');print(r)
