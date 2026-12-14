import argparse,json,subprocess,sys,tempfile
from PIL import Image
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);p.add_argument('--artifacts',type=Path);a=p.parse_args()
def object(id,v,t,base,alpha=1,emission=0):
    return {'id':id,'vertices':v,'triangles':t,'base':base,'alpha':alpha,'roughness':.65,'metallic':.1,'emission':emission}
def plane(id,s,z,base,alpha=1,emission=0,x=0):
    return object(id,[[x-s,-s,z],[x+s,-s,z],[x+s,s,z],[x-s,s,z]],[[0,1,2],[0,2,3]],base,alpha,emission)
cube=object('Monolith',[[i*.4,j*.4,k*.81+.02] for i,j,k in [(-1,-1,0),(1,-1,0),(1,1,0),(-1,1,0),(-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)]],[[0,2,1],[0,3,2],[4,5,6],[4,6,7],[0,1,5],[0,5,4],[1,2,6],[1,6,5],[2,3,7],[2,7,6],[3,0,4],[3,4,7]],[.9,.28,.2])
def camera(id,pos):
    return {'id':id,'position':pos,'target':[0,0,.28],'kind':'ORTHO','lens':5}
job={'size':[64,64],'transparent':True,'world':[.15,.2,.3],'exposure':.2,
   'objects':[plane('Ground',1.35,0,[.23,.45,.33]),cube,
     plane('Shade',.3,.62,[.12,.34,.75],.44,x=-.85),plane('Emitter',.23,.63,[1,.56,.21],1,7,x=.9)],
   'lights':[{'position':[-1,-2,3],'target':[0,0,0],'radius':1.3,'rgb':[1,.85,.7],'energy':110}],
   'cameras':[camera('front',[2.2,-4,3]),camera('side',[4,1.3,3])],
   'profiles':[{'id':'raster','kind':'raster','samples':12,'camera':'front','denoise':False},
     {'id':'draft','kind':'trace','samples':4,'camera':'front','denoise':False},
     {'id':'refine','kind':'trace','samples':16,'camera':'front','denoise':True},
     {'id':'alt','kind':'trace','samples':4,'camera':'side','denoise':False},
     {'id':'control','kind':'trace','samples':4,'camera':'front','denoise':False,'hidden':['Monolith']}]}
with tempfile.TemporaryDirectory() as td:
    d=Path(td);p=d/'job.json';o=a.artifacts or (d/'out');p.write_text(json.dumps(job))
    q=subprocess.run([sys.executable,str(ROOT/'tools/mossrail_creative_render.py'),str(p),str(o)],text=True,capture_output=True)
    assert q.returncode==0,q.stderr
    rec=json.loads(q.stdout)
    def preview(k): return np.array(Image.open(o/k/'preview.png'))
    raster,draft,refine,alt=map(preview,('raster','draft','refine','alt'))
    assert all(i.shape==(64,64,4) and i[:,:,3].min()==0 and i[:,:,3].max()==255 for i in (raster,draft,refine,alt))
    view_delta=float(np.mean(np.abs(draft.astype(float)-alt))); assert view_delta>2,view_delta
    refine_delta=float(np.mean(np.abs(draft.astype(float)-refine))); assert refine_delta>.15,refine_delta
    # Shared camera should have overlapping silhouettes, not a different view.
    u=raster[:,:,3]>128;v=refine[:,:,3]>128
    assert (u&v).sum()/(u|v).sum()>.90
    for r in rec['profiles']:
        for k in r['passes']:
            exr=o/r['id']/(k+'0001.exr')
            assert exr.read_bytes()[:4]==b'v/1\x01'
        assert r['seconds']>0 and r['hardware_vram_bytes'] is None
    assert rec['profiles'][2]['denoise']=='normal-guided bilateral' and rec['profiles'][2]['bvh']
    assert (o/'refine'/'Linear0001.exr').read_bytes()!=(o/'refine'/'Composited0001.exr').read_bytes()
    def exr(profile,kind):
        b=subprocess.check_output(['ffmpeg','-v','error','-threads','1','-i',str(o/profile/(kind+'0001.exr')),
          '-frames:v','1','-f','rawvideo','-pix_fmt','gbrapf32le','-threads','1','-'])
        return np.frombuffer(b,dtype='<f4').reshape(4,64,64)
    ida,idb=[exr(k,'IndexOB')[0] for k in ('draft','control')]
    A,B=[exr(k,'DiffDir')[:3].mean(0) for k in ('draft','control')]
    restored=int(np.sum(np.isclose(ida,1)&np.isclose(idb,1)&(B-A>.01)))
    assert restored>15,restored
    assert exr('refine','Linear')[:3].max()>1
    e={'section':140,'shadowed_ground_pixels':restored,'profiles':rec['profiles'],'reference_silhouette_iou':float((u&v).sum()/(u|v).sum()),
       'shadow_depth_normal_ids_exported':True,'camera_change_mean':float(np.mean(np.abs(draft.astype(float)-alt))),
       'denoised_difference':float(np.mean(np.abs(draft.astype(float)-refine)))}
a.evidence.write_text(json.dumps(e,indent=2)+'\n');print(e)
