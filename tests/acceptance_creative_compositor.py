import argparse,base64,json,shutil,subprocess,sys,tempfile
from pathlib import Path
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parents[1];p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
def cli(p,out,*args):subprocess.run([sys.executable,str(ROOT/'tools/mossrail_creative_compositor.py'),str(p),str(out),*args],check=True,stdout=subprocess.DEVNULL)
n=32
with tempfile.TemporaryDirectory() as t:
    w=Path(t);front=np.zeros((n,n,4),np.float32)
    front[8:24,8:24]=[.8,.28,.05,.5];front[15:17,15:17,:3]=[3,2,1]
    matte=np.zeros((n,n,4),np.float32);matte[:,:,:]=[.05,.10,.15,.25]
    depths=np.full((n,n),8,dtype=np.float32);depths[:,8:24]=2
    normals=np.zeros((n,n,3),np.float32);normals[8:24,8:24,2]=1
    ids=np.zeros((n,n),np.int32);ids[8:24,8:24]=7
    mv=np.zeros((n,n,2),np.float32);mv[:,:,0]=4
    sources={'Front':(front,'color'),'Back':(matte,'color'),'Z':(depths,'depth'),'N':(normals,'normals'),'Object':(ids,'ids'),'Velocity':(mv,'motion')}
    graph={}
    for k,(v,kind) in sources.items():
        np.save(w/(k+'.npy'),v);graph[k]={'op':'source','kind':kind,'format':'npy','file':k+'.npy'}
    graph.update(Mask={'op':'mask-id','inputs':['Object'],'params':{'id':7}},
      Facing={'op':'mask-normal','inputs':['N'],'params':{'direction':[0,0,1],'cosine':.91}},
      Near={'op':'mask-depth','inputs':['Z'],'params':{'near':.5,'far':3}},
      Cut={'op':'apply-mask','inputs':['Front','Mask']},
      Over={'op':'over','inputs':['Cut','Back']},
      Rated={'op':'grade','inputs':['Over'],'params':{'exposure':.15,'gain':[1,.95,.92],'saturation':.9}},
      Glow={'op':'bloom','inputs':['Rated'],'params':{'amount':.75,'sigma':1.8,'threshold':1}},
      Focus={'op':'dof','inputs':['Glow','Z'],'params':{'focus':2,'strength':6}},
      Blur={'op':'motion-blur','inputs':['Focus','Velocity'],'params':{'amount':1}})
    spec={'size':[n,n],'frames':3,'fps':6,'video':True,'nodes':graph,
        'outputs':{'beauty':'Blur','raw':'Over','mask':'Mask','facing':'Facing','near':'Near','focus':'Focus','grade':'Rated','bloom':'Glow'}}
    src=w/'job.json';src.write_text(json.dumps(spec));seq=w/'seq';preview=w/'preview'
    cli(src,seq);cli(src,preview,'--preview','1')
    proof=json.loads((preview/'report.json').read_text())
    assert base64.b64decode(proof['preview_png_base64'])==(seq/'beauty-0001.png').read_bytes()
    m=np.load(seq/'raw-0001.npy')
    assert np.allclose(m[8,8],[.825,.33,.125,.625]) and np.allclose(m[0,0],matte[0,0])
    assert np.array_equal(np.load(seq/'mask-0001.npy'),np.load(seq/'facing-0001.npy'))
    assert int(np.load(seq/'near-0001.npy').sum())==512
    grade=np.load(seq/'grade-0001.npy');glow=np.load(seq/'bloom-0001.npy');focus=np.load(seq/'focus-0001.npy')
    assert glow[12,12,0]>grade[12,12,0] and np.array_equal(glow[:,:,3],grade[:,:,3])
    assert np.array_equal(glow[:,8:24],focus[:,8:24])
    blur=np.load(seq/'beauty-0001.npy');assert blur[12,7,3]>focus[12,7,3]
    graph['Video']={'op':'source','kind':'color','format':'video','file':'seq/beauty.mp4'}
    spec.update(outputs={'beauty':'Video'},video=False);src.write_text(json.dumps(spec));v=w/'from-video'
    cli(src,v,'--preview','2');img=np.asarray(Image.open(v/'beauty-0002.png'));assert img[:,:,3].min()==255
    assert np.abs(img[:,:,:3].astype(float)-np.asarray(Image.open(seq/'beauty-0002.png'))[:,:,:3]).mean()<8
    # Wrong port is rejected before input decoding.
    spec['outputs']={'beauty':'Mask'};src.write_text(json.dumps(spec))
    q=subprocess.run([sys.executable,str(ROOT/'tools/mossrail_creative_compositor.py'),str(src),str(w/'bad')],capture_output=True,text=True)
    assert q.returncode==2 and 'beauty requires color' in q.stderr
    report={'section':141,'frames':3,'isolated_passes':8,'preview_png_identical':True,'video_roundtrip':True,
        'alpha_center':float(m[8,8,3]),'bloom_preserved_alpha':True,'mask_ids':256,'scope':'scene-linear CPU compositor'}
a.evidence.write_text(json.dumps(report,indent=2)+'\n');print(report)
