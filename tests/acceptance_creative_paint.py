"""Compare analytic kernels and validate a reversible local HDR filter stack."""
import argparse,io,subprocess,sys,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_creative_paint import conv,sep,operation
from mossrail_document import decode,encode,sha
F=ROOT/'fixtures/studio-grade/mosspaint'
def generate():
    dst=F/'analytic-grid.png'
    im=Image.new('RGBA',(7,7));im.putdata([(40+x*8,20+y*7,80,255) for y in range(7) for x in range(7)])
    im.putpixel((2,2),(230,80,30,255));im.putpixel((3,4),(24,24,200,64));im.save(dst)
    p={'path':str(dst.relative_to(ROOT)),'sha256':sha(dst.read_bytes())}
    def layer(i,d,m=None,enabled=True):
        return {'id':i,'enabled':enabled,'mask':m,'operation':d}
    mask={'kind':'rectangle','bounds':[1,1,6,6]}
    stack=[layer('levels',{'kind':'levels','low':0,'high':.95,'gamma':1.15},mask),
           layer('curves',{'kind':'curves','points':[[0,0],[.5,.62],[1,1]]},mask),
           layer('balance',{'kind':'balance','gain':[1.1,1.15,1.05],'offset':[0,.01,0]},mask),
           layer('gradient',{'kind':'gradient','axis':'vertical','from':[.04,.01,.002],'to':[.4,.1,.05],'opacity':.25},mask),
           layer('clone',{'kind':'clone','source_rect':[1,1,3,3],'target':[4,4],'opacity':.7},mask),
           layer('healing',{'kind':'heal','source_rect':[1,1,3,3],'target':[3,3],'opacity':.4},mask),
           layer('hdr',{'kind':'compose-hdr','overlay':p,'exposure_ev':4,'opacity':.8},mask),
           layer('exposure',{'kind':'exposure','stops':1},mask),
           layer('blur-preview',{'kind':'blur','kernel':[1,2,1]},mask,False)]
    job={'source':p,'stack':stack,'preview':'reinhard','proof':{'profile':None,'intent':1}}
    (F/'graded-stack.json').write_bytes(encode(job))
def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path);p.add_argument('--write-fixture',action='store_true');a=p.parse_args()
    if a.write_fixture:generate()
    s=np.zeros((7,7,1));s[3,3,0]=1;one=[.25,.5,.25]
    reference=np.zeros_like(s);reference[2:5,2:5,0]=np.outer(one,one)
    assert np.array_equal(sep(s,one),reference)
    assert np.array_equal(conv(s,np.outer(one,one).tolist()),reference)
    art=np.concatenate([np.repeat(s,3,2),np.ones((7,7,1))],axis=2)
    noise=operation(art,{'kind':'median','radius':1},None);assert noise[3,3,0]==0
    morph=operation(art,{'kind':'morphology','radius':1,'mode':'dilate','channel':'rgb'},None)
    assert morph[2:5,2:5,0].sum()==9
    dense=operation(art,{'kind':'sharpen','kernel':[1,2,1],'amount':1},None);assert dense[3,3,0]==1.75
    proof=subprocess.run([sys.executable,'tools/mossrail_creative_paint.py','--job',
                          'fixtures/studio-grade/mosspaint/graded-stack.json','--zip'],
                         cwd=ROOT,check=True,capture_output=True,timeout=18)
    z=zipfile.ZipFile(io.BytesIO(proof.stdout));assert z.testzip() is None
    r=decode(z.read('report.json'));assert sha(z.read('source.png'))==r['source_sha256']
    assert z.read('source.png')==(F/'analytic-grid.png').read_bytes()
    assert z.read('stack.json')==(F/'graded-stack.json').read_bytes()
    assert r['hdr_values_over_one']>0 and r['linear_peak']>2
    assert r['proof']['alpha_preserved'] and not r['layers'][-1]['changed_pixels']
    assert all(x['protected_pixels']==24 for x in r['layers'])
    hdr=np.load(io.BytesIO(z.read('linear-rgba-f32.npy')),allow_pickle=False)
    assert hdr.dtype==np.dtype('<f4') and hdr.shape==(7,7,4) and np.max(hdr[:,:,:3])>2
    for k in ('clone','healing'):assert next(r['changed_pixels'] for r in r['layers'] if r['id']==k)>0
    if a.evidence:a.evidence.mkdir(parents=True,exist_ok=True);(a.evidence/'paint-proof.zip').write_bytes(proof.stdout)
    sys.stdout.buffer.write(encode({'verified':True,'reference_kernel_matched':True,'source_byte_identical':True,
                                   'protected_pixels':24,'layers_in_editable_stack':len(r['layers']),
                                   'local_patch_verified':True,'hdr_peak':r['linear_peak'],'soft_proof_alpha_preserved':True}))
if __name__=='__main__':main()
