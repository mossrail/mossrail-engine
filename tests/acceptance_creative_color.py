"""Indexed PNG round-trip, actual ICC conversion and analytical color checks."""
import argparse,io,json,subprocess,sys,zipfile
from copy import deepcopy
from pathlib import Path
from PIL import Image,ImageCms
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import decode,encode,sha
from mossrail_creative_color import run,linear,srgb,contrast,gamut_p3_rgb,perceptual
D=ROOT/'fixtures/studio-grade/mosscolor'
CFG=dict(algorithm='median-cut',metric='oklab',colors=6,locked=['000000','ffffff'],forbidden=['ff00ff'],
 input_space='embedded-icc',hue_deg=0,ramps=[],remap=[],contrast=[[1,2]])
def fixture():
    p=[(0,0,0,0),(0,0,0,255),(255,255,255,255),(216,16,28,255),(225,32,42,255),(250,65,45,255),
       (18,180,145,255),(14,171,133,255),(1,160,115,255),(29,58,209,255),(41,64,231,255),(255,0,255,255)]
    im=Image.new('RGBA',(4,3));im.putdata(p);b=io.BytesIO()
    im.save(b,format='PNG',icc_profile=ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes())
    return b.getvalue()
def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path);p.add_argument('--write-fixture',action='store_true');a=p.parse_args()
    if a.write_fixture:
        (D/'icc-grid.png').write_bytes(fixture());(D/'palette.json').write_bytes(encode(CFG))
    raw=(D/'icc-grid.png').read_bytes()
    assert abs(srgb(linear(.537))-.537)<1e-7
    assert contrast((0,0,0),(255,255,255))==21
    assert gamut_p3_rgb((0,255,0))==((0,255,0),True)
    assert abs(perceptual((255,255,255),'lab')[0]-100)<1e-4
    assert perceptual((255,0,0),'oklab')!=perceptual((0,255,0),'oklab')
    algs={}
    for algo,metric in [('median-cut','oklab'),('k-means','lab'),('octree','oklab')]:
        r,b,idx=run(raw,{**CFG,'algorithm':algo,'metric':metric})
        assert r['locked_slots']==[1,2] and idx[:3]==bytes([0,1,2])
        assert r['profile']['icc_transform'] and r['srgb_icc_bytes']>128
        assert r['png_roundtrip'] and r['output_palette'][1:3]==['000000ff','ffffffff'] and 'ff00ffff' not in r['output_palette']
        assert r['contrast'][0]['ratio']==21 and r['max_perceptual_distance']<95
        assert r['transparent_pixels']==1
        algs[algo]={'palette_size':len(r['output_palette']),'max_distance':r['max_perceptual_distance']}
    moved={**CFG,'hue_deg':16,'ramps':[{'slots':[3,4],'from':'203f7a','to':'72bfac'}],'remap':[[4,3]]}
    r,_,i=run(raw,moved)
    assert r['output_palette'][3:5]==['203f7aff','72bfacff'] and 4 not in i
    invalid={**moved,'ramps':[{'slots':[1,3],'from':'345678','to':'abcdef'}]}
    try:run(raw,invalid)
    except ValueError as e:assert 'protected' in str(e)
    else:raise AssertionError('Forbidden locked ramp changed an anchor.')
    command=[sys.executable,'tools/mossrail_creative_color.py','--input',str(D/'icc-grid.png'),'--palette',str(D/'palette.json'),'--zip']
    q=subprocess.run(command,cwd=ROOT,check=True,capture_output=True,timeout=12)
    z=zipfile.ZipFile(io.BytesIO(q.stdout));assert z.testzip() is None
    review=decode(z.read('report.json'))
    assert review['index_sha256']==sha(z.read('indexes.u8')) and review['forbidden_colors_emitted']==0
    if a.evidence:
        a.evidence.mkdir(parents=True,exist_ok=True);(a.evidence/'palette-roundtrip.zip').write_bytes(q.stdout)
    sys.stdout.buffer.write(encode({'verified':True,'quantizers':algs,'png_index_roundtrip':True,'icc_transform':True,
                                   'gamut_clip_reported':True,'contrast_black_white':21,'forbidden_colors_emitted':0,
                                   'locked_slots_preserved':True,'alpha_index_zero_preserved':True}))
if __name__=='__main__':main()
