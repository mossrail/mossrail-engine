import argparse,io,json,shutil,subprocess,sys,tempfile
from pathlib import Path
from zipfile import ZipFile
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_creative_document import Store,ingest,emit,enc_png,KINDS
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
with tempfile.TemporaryDirectory() as t:
    tmp=Path(t);s=Store(tmp/'store')
    im=enc_png(Image.new('RGBA',(16,16),(46,85,125,200)));im2=enc_png(Image.new('RGBA',(8,8),(40,90,174,145)))
    b=s.put(im);c=s.put(im2);assert b==s.put(im) and len(list((tmp/'store'/'blobs').iterdir()))==2
    stack={'size':[16,16],'layers':[{'name':'Luz','blob':c,'offset':[5,-2],'opacity':.65,'visible':True},
           {'name':'Chão','blob':b,'offset':[0,0],'opacity':1,'visible':True},{'name':'Oculta','blob':c,'offset':[0,0],'opacity':1,'visible':False}]}
    ora=emit('ora',stack,s);assert ingest('ora',ora,s)==stack and emit('ora',stack,s)==ora
    with ZipFile(io.BytesIO(ora)) as z:
        canvas=np.array(Image.open(io.BytesIO(z.read('mergedimage.png'))));assert np.array_equal(canvas[14,2],[46,85,125,200])
        assert canvas[0,6,3]>200 and z.namelist()[0]=='mimetype'
    mesh=ingest('obj',b'v 0 0 0\nv 1 0 0\nv 0 1 0\nvt 0 0\nvt 1 0\nvt 0 1\nf 1/1 2/2 3/3\n',s)
    for k in ('gltf','obj'):assert mesh==ingest(k,emit(k,mesh,s),s)
    original=json.loads((ROOT/'fixtures/studio-grade/mossvector/technical-plan.json').read_text())
    svg=emit('svg',original,s);assert len(ingest('svg',svg,s)['draws'])==len(original['draws'])
    pal={'colors':[[9,20,30],[1,42,30]]};assert ingest('gpl',emit('gpl',pal,s),s)==pal
    sheet={'texture':b,'frames':[{'rect':[0,0,8,8],'ms':70},{'rect':[8,8,8,8],'ms':90}]}
    assert ingest('spritesheet',emit('spritesheet',sheet,s),s)==sheet and ingest('png',im,s)=={'size':[16,16]}
    legacy={'version':1,'label':'Corridor','items':[
       {'kind':'layers','id':'stack','format':'ora','blob':s.put(ora),'metadata':stack},
       {'kind':'cels','id':'walk','format':'spritesheet','metadata':sheet,'links':[['references','background']]},
       {'kind':'meshes','id':'ramp','format':'gltf','metadata':mesh},
       {'kind':'rigs','id':'rig','format':'native','metadata':{'bones':[{'id':'hip'}]}},
       {'kind':'graphs','id':'layergraph','format':'native','metadata':{'seed':42}},
       {'kind':'materials','id':'floor','format':'native','metadata':{'roughness':.5}},
       {'kind':'references','id':'background','format':'png','blob':b}]}
    A=s.save(legacy,None);id_,loaded=s.read()
    assert id_==A and loaded['version']==2 and set(loaded['sections'])==KINDS
    procs=[]
    for j in range(2):
        v=dict(loaded,title='Concurrent '+str(j));f=tmp/('v'+str(j)+'.json');f.write_text(json.dumps(v))
        procs.append(subprocess.Popen([sys.executable,str(ROOT/'tools/mossrail_creative_document.py'),str(s.root),'save',str(f),'--expect',A],
                                      stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True))
    docs=[q.communicate() for q in procs]
    assert sorted(q.returncode for q in procs)==[0,2] and any('stale revision' in e for _,e in docs)
    B=s.read()[0];assert B!=A
    (s.root/'blobs'/B).write_bytes(b'corrupted')
    try:s.read()
    except ValueError as e:assert 'integrity' in str(e)
    else:raise AssertionError('corrupt revision accepted')
    assert s.recover()==A and s.read()[1]==loaded
    raw=io.BytesIO()
    with ZipFile(raw,'w') as z:z.writestr('../unsafe.png',b'x')
    try:ingest('ora',raw.getvalue(),s)
    except ValueError as e:assert 'unsafe' in str(e)
    else:raise AssertionError('traversal entry accepted')
    r={'section':146,'formats':['png','ora','svg','gltf','obj','gpl','spritesheet'],'native_sections':len(loaded['sections']),
       'layers_roundtripped':3,'migrated_from':1,'recover_hash':A,'single_writer_won':True,'corrupt_revision_refused':True}
a.evidence.write_text(json.dumps(r,indent=2)+'\n');print(r)
