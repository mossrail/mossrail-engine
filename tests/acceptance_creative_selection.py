"""Verify selections, soft edges, reversible rotations, kernels and byte protection."""
import argparse,io,subprocess,sys,zipfile
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import decode,encode
from mossrail_creative_selection import run,mask_expr,render,mapping
D=ROOT/'fixtures/studio-grade/mossselection'
W=H=9
RED=(245,0,0,255); INV=(0,0,230,0)
WHITE=(245,0,0,128)
def serial(rows):
    f=io.BytesIO();im=Image.new('RGBA',(W,H));im.putdata(rows);im.save(f,format='PNG');return f.getvalue()
def rgba(raw):
    return Image.open(io.BytesIO(raw)).convert('RGBA').tobytes()
def p(raw,x,y):
    at=4*(y*W+x);return tuple(raw[at:at+4])
def m(kind,**kw):return {'kind':kind,**kw}
rect=m('rectangle',bounds=[1,1,6,7]);ell=m('ellipse',bounds=[1,1,8,8])
full=m('all')
prot=m('subtract',a=m('feather',source=m('expand',source=m('intersect',a=rect,b=ell),radius=1),radius=1),
       b=m('rectangle',bounds=[0,0,1,9]))
JOB={'selection':m('union',a=m('wand',seed=[2,3],tolerance=0),
                   b=m('channel',channel='a',low=120,high=150,soft=True)),
     'write_mask':prot,'kernel':'lanczos','transform':m('rotate-scale',center=[4,4],offset=[1,1],degrees=15,scale=[1,1])}
def source():
    raw=[INV]*(W*H)
    for x,y,k in [(2,3,RED),(3,3,RED),(7,7,RED),(3,4,WHITE)]:raw[y*W+x]=k
    return raw
def main():
    q=argparse.ArgumentParser();q.add_argument('--evidence',type=Path);q.add_argument('--write-fixture',action='store_true');a=q.parse_args()
    rows=source();raw=serial(rows);src=rgba(raw)
    if a.write_fixture:(D/'technical-grid.png').write_bytes(raw);(D/'masked-edit.json').write_bytes(encode(JOB))
    assert rgba((D/'technical-grid.png').read_bytes())==src
    w=mask_expr(m('wand',seed=[2,3],tolerance=0),src,W,H);g=mask_expr(m('by-color',color='f50000ff',tolerance=0),src,W,H)
    assert w.count(255)==2 and g.count(255)==3 and not w[7*W+7] and g[7*W+7]
    a1=mask_expr(m('lasso',points=[[1,1],[5,1],[1,5]]),src,W,H)
    assert a1[W+1]==255 and a1[5*W+5]==0
    a2=mask_expr(m('channel',channel='a',low=100,high=150,soft=True),src,W,H)
    assert len(set(a2))==2 and a2[4*W+3]==128
    pad=mask_expr(m('expand',source=rect,radius=1),src,W,H);er=mask_expr(m('erode',source=rect,radius=1),src,W,H)
    hi=mask_expr(rect,src,W,H)
    assert pad.count(255)>hi.count(255)>er.count(255)
    x=mask_expr(m('xor',a=rect,b=rect),src,W,H)
    assert not any(x)
    plain=serial([(0,0,0,0) if x==INV else x for x in rows]);s=rgba(plain);cover=bytes([255])*(W*H)
    r90=m('rotate-scale',center=[4,4],offset=[0,0],degrees=90,scale=[1,1])
    rotated=render(s,W,H,cover,cover,r90,'nearest')
    assert p(rotated,5,2)==RED
    back=render(rotated,W,H,cover,cover,{**r90,'degrees':-90},'nearest')
    assert back==s
    scale=m('rotate-scale',center=[4,4],offset=[.4,.3],degrees=13,scale=[1.5,1.5])
    results=set()
    for k in ('nearest','bilinear','bicubic','lanczos','pixel-aware'):
        result=render(src,W,H,cover,cover,scale,k)
        assert not any(p(result,i%W,i//W)[2] for i in range(W*H))
        results.add(result)
    assert len(results)>=4
    pts=[[0,0],[8,0],[8,8],[0,8]];quad=m('perspective',**{'from':pts,'to':[[1,0],[8,1],[7,8],[0,7]]})
    src_pt=mapping(quad)(1,0);assert abs(src_pt[0])<1e-8 and abs(src_pt[1])<1e-8
    warp=m('warp',patches=[{'from':[[0,0],[8,0],[0,8]],'to':[[1,1],[8,0],[0,8]]}])
    assert mapping(warp)(1,1)==(0.,0.)
    liquid=m('liquify',center=[3,3],drag=[2,1],radius=3,strength=1)
    assert mapping(liquid)(3,3)==(1.,2.) and mapping(liquid)(7,7)==(7.,7.)
    q=subprocess.run([sys.executable,'tools/mossrail_creative_selection.py','--input',str(D/'technical-grid.png'),
                       '--job',str(D/'masked-edit.json'),'--zip'],cwd=ROOT,check=True,capture_output=True,timeout=15)
    z=zipfile.ZipFile(io.BytesIO(q.stdout));assert z.testzip() is None
    report=decode(z.read('receipt.json'));out=rgba(z.read('transformed.png'))
    assert report['protected_before_sha256']==report['protected_after_sha256'] and report['protected_pixels']>=9
    assert all(p(out,0,y)==p(src,0,y) for y in range(H))
    assert report['soft_destination_pixels']>0 and report['changed_pixels']>0
    if a.evidence:a.evidence.mkdir(parents=True,exist_ok=True);(a.evidence/'masked-transform.zip').write_bytes(q.stdout)
    sys.stdout.buffer.write(encode({'verified':True,'analytical_kernels':5,'rotation_90_inverse_byte_exact':True,
                                   'protected_pixels':report['protected_pixels'],'soft_destination_pixels':report['soft_destination_pixels'],
                                   'perspective_warp_liquify_sampled':True,'no_hidden_rgb_bleed':True}))
if __name__=='__main__':main()
