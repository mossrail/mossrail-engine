import argparse,copy,json,shutil,subprocess,sys,tempfile
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_creative_hybrid import render,Camera
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);p.add_argument('--preview',type=Path);a=p.parse_args()
def slab(x,y,z,r,c,**kw):
    return dict(kind='mesh',vertices=[[x-r,-y,z],[x+r,-y,z],[x+r,y,z],[x-r,y,z]],
                triangles=[[0,1,2],[0,2,3]],rgba=c,**kw)
with tempfile.TemporaryDirectory() as t:
    root=Path(t);assets=ROOT/'demos/portable/ronda-neon-gerador/art/game'
    for k in ('viajante.png','rua.png','guardiao.png'):shutil.copyfile(assets/k,root/k)
    px=np.tile(np.linspace(0,255,15,dtype=np.uint8),(30,1));Image.fromarray(px).save(root/'depth.png')
    doc={'size':[192,132],'camera':{'focus':[0,0,0],'towards_eye':[0,-.6,.8],'pixels_per_unit':20},
         'light':[-.4,-.6,1],'receiver_z':0,
         'layers':[{'kind':'plate','file':'rua.png','screen':[-96,-25],'depth':-50,'parallax':.35},
                   slab(0,1.5,0,5,[.20,.22,.27,1],receives_shadow=True),
                   slab(0,.55,.89,.92,[.18,.13,.34,1],casts_shadow=True),
                   {'kind':'sprite','file':'viajante.png','position':[0,0,0],'anchor':[7,30],'native_scale':1,'lit':False},
                   {'kind':'sprite','file':'guardiao.png','position':[2,.35,0],'anchor':[7,30],'native_scale':1,
                    'depth_map':{'file':'depth.png','range':.3}}]}
    assert np.array_equal(Camera({'focus':[0,0,0],'towards_eye':[0,0,1],'pixels_per_unit':20},[192,132]).project([0,0,0]),[96,66,0])
    base=render(doc,root);i=base[1];rec=base[4]
    shifts=[];counts=[]
    for x in [-2,0,2]:
        r=copy.deepcopy(doc);r['layers'][3]['position'][0]=x
        f=render(r,root);counts.append(int((f[1]==4).sum()))
    assert counts[0]>counts[1] and counts[2]>counts[1] and rec['shadow_pixels']>100
    assert len(np.unique(base[2][i==5]))>5
    r=copy.deepcopy(doc);r['layers'][3]['position'][0]=-2
    original=render(r,root)
    r['layers'][3]['position'][0]+=.019
    snap=render(r,root);assert np.array_equal(original[0],snap[0])
    r['layers'][3]['position'][0]+=.031
    moved=render(r,root)
    old=original[1]==4;new=moved[1]==4
    assert np.array_equal(old[:,:-1],new[:,1:]) and new.sum()==old.sum()
    check=np.roll(original[0],1,axis=1);assert np.array_equal(check[new],moved[0][new])
    r=copy.deepcopy(doc);r['camera']['focus'][0]=.5
    shifted=render(r,root)
    assert shifted[4]['layers']['1']['left']-rec['layers']['1']['left']==-3
    assert shifted[4]['layers']['4']['left']-rec['layers']['4']['left']==-10
    r=copy.deepcopy(doc);r['layers'][2]['casts_shadow']=False
    unlit=render(r,root);shadow=int(np.sum((i==2)&np.any(base[0]<unlit[0],axis=2)))
    assert shadow>80
    r=copy.deepcopy(doc);r['layers'][2]['rgba'][3]=.4
    pane=render(r,root);assert np.any((i==3)&np.any(pane[0]!=base[0],axis=2))
    inp=root/'job.json';inp.write_text(json.dumps(doc));out=root/'out'
    subprocess.run([sys.executable,str(ROOT/'tools/mossrail_creative_hybrid.py'),str(inp),str(out)],check=True)
    assert np.array_equal(np.array(Image.open(out/'frame.png')),base[0])
    if a.preview:a.preview.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(out/'frame.png',a.preview)
    info={'section':142,'visibility_before_under_after':counts,'shadowed_receiver_pixels':shadow,'pixel_snap':True,
          'depth_map_levels':len(np.unique(base[2][i==5])),'parallax_plate_vs_sprite_displacement':[-3,-10],
          'asset':'existing ImageGen Ronda Neon sprites at 1:1'}
a.evidence.write_text(json.dumps(info,indent=2)+'\n');print(info)
