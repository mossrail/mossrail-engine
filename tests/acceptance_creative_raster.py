"""Linear analytical fixtures, sparse cache witnesses, and native MossCanvas bridge."""
import argparse,io,subprocess,sys,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_creative_raster import C,SCHEMA,ZERO,Raster,pd,norm
from mossrail_document import decode,encode,sha
FIX=ROOT/'fixtures/studio-grade/raster-layers'
def tile(at,vals,base):
    a=[base]*C
    for i,v in vals.items():a[i]=v
    return {'at':at,'samples':a}
def layer(i,kind='raster',fmt='rgba',**extra):
    return {'id':i,'kind':kind,'format':fmt,'tiles':[],'mask':None,'blend':'normal','pd':'source-over',
            'opacity':1,'clip':False,'alpha_lock':False,'visible':True,'adjust':None,'children':[],**extra}
def fixture(depth):
    red=(1.,0.,0.,1.);blue_half=(0.,0.,1.,.5);white=(1.,1.,1.,1.)
    return {'schema':SCHEMA,'size':[48,16],'depth':depth,'palette':[ZERO,red,white],
      'layers':[
        layer('indexed-base',fmt='index',tiles=[tile([0,0],{0:1,1:1,3:1},0),tile([1,0],{0:2},0)]),
        layer('group',kind='group',children=[
          layer('clipped-origin',tiles=[tile([0,0],{0:blue_half,4:blue_half},ZERO)]),
          layer('clipped-upper',clip=True,tiles=[tile([0,0],{0:white,4:white,5:white},ZERO)],
             mask=[tile([0,0],{0:1.,4:0.,5:1.},0.)],opacity=.5),
        ],mask=[tile([0,0],{0:1.,4:1.},0.)]),
        layer('adjust',kind='adjustment',adjust={'gain':.5,'offset':0.},mask=[tile([0,0],{3:1.},0.)]),
        layer('lock',tiles=[tile([1,0],{1:blue_half},ZERO)],alpha_lock=True),
        layer('reference',kind='reference',tiles=[tile([2,0],{0:red},ZERO)])
      ]}
def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path);p.add_argument('--write-fixture',action='store_true');a=p.parse_args()
    if a.write_fixture:(FIX/'analytic-16.json').write_bytes(encode(fixture(16)))
    assert (FIX/'analytic-16.json').read_bytes()==encode(fixture(16))
    assert pd((1.,0.,0.,1.),(0.,0.,1.,.5),'source-over','normal')==(.5,0.,.5,1.)
    assert pd((1.,0.,0.,.25),(0.,0.,1.,.5),'source-in','normal')==(0.,0.,1.,.125)
    assert pd((1.,0.,0.,.25),(0.,0.,1.,.5),'destination-out','normal')==(1.,0.,0.,.125)
    assert pd((.25,.75,.5,1.),(.5,.5,.5,1.),'source-over','multiply')==(.125,.375,.25,1.)
    assert pd((.25,.75,.5,1.),(.5,.5,.5,1.),'source-over','screen')==(.625,.875,.75,1.)
    result={}
    script=[{'layer':'lock','x':17,'y':0,'value':[1.,0.,0.,1.]},
            {'layer':'lock','x':18,'y':0,'value':[0.,1.,0.,1.]}]
    for depth in (8,16,32):
        doc=Raster(fixture(depth));b,st=doc.preview();assert st['recomposited_tiles']==3
        pix,_=doc.tile((0,0))
        assert pix[1]==(1.,0.,0.,1.) and pix[3]==(norm(.5,depth),0.,0.,1.)
        a_half=norm(.5,depth)
        # White clipped on blue with .5 opacity × base alpha; all composited over opaque red.
        cover=.5*a_half
        assert all(abs(u-v)<1e-7 for u,v in zip(pix[0],(norm(1-a_half+a_half*cover,depth),norm(cover,depth),
                   norm(a_half+cover*(1-a_half),depth),1.)))
        assert pix[4]==(0.,0.,1.,a_half) and pix[5]==ZERO
        assert b[32*4:32*4+4]==bytes(4)
        show,_=doc.preview(True);assert show[32*4:32*4+4]==b'\xff\x00\x00\xff'
        re=Raster(decode(encode(doc.to_dict())))
        assert encode(re.to_dict())==encode(doc.to_dict()) and re.preview()[0]==b
        pre=doc.layers[0]['tiles'][(0,0)]
        edit=doc.edit(script)
        assert edit.layers[0]['tiles'][(0,0)] is pre and doc.layers[3]['tiles'][(1,0)] is not edit.layers[3]['tiles'][(1,0)]
        assert edit.preview()[1]=={'reused_tiles':2,'recomposited_tiles':1}
        out,_=edit.tile((1,0))
        assert out[1]==(1.,0.,0.,a_half) and out[2]==ZERO
        try:doc.edit(script+[{'layer':'reference','x':33,'y':0,'value':[0,0,0,1]}])
        except ValueError:pass
        else:raise AssertionError('Reference editing was not blocked')
        assert doc.preview()[0]==b
        result[str(depth)]={'rgba_sha256':sha(b),'roundtrip_layers':len(re.layers),'dirty_tiles':1,'shared_tiles_unchanged':True}
    if a.write_fixture:(FIX/'edit.json').write_bytes(encode(script))
    z=subprocess.run([sys.executable,'tools/mossrail_creative_raster.py','--document',str(FIX/'analytic-16.json'),
                      '--edit',str(FIX/'edit.json'),'--zip'],cwd=ROOT,check=True,capture_output=True,timeout=15)
    bundle=zipfile.ZipFile(io.BytesIO(z.stdout));assert bundle.testzip() is None
    canvas=decode(bundle.read('moss-canvas.json'));receipt=decode(bundle.read('receipt.json'))
    assert receipt['reused_tiles']==2 and sha(bytes(canvas['documents']['canvas']['rgba']))==receipt['preview_srgb_rgba8_sha256']
    if a.evidence:a.evidence.mkdir(parents=True,exist_ok=True);(a.evidence/'raster-proof.zip').write_bytes(z.stdout)
    sys.stdout.buffer.write(encode({'verified':True,'depths':result,'porter_duff_and_blend_math_verified':True,
                                  'mask_clip_alpha_lock_adjust_reference':True,'moss_canvas_preview_bridge':True}))
if __name__=='__main__':main()
