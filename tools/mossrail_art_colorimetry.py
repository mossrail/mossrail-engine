"""§161: scene colorimetry, gamut reports and contrast with alpha."""
import argparse,io,json,math
from pathlib import Path
from PIL import Image,ImageCms
import numpy as np
from mossrail_creative_color import P3_TO_XYZ,SRGB_TO_XYZ
from mossrail_art_grid import need,sha,png,rawzip

SRGB=np.array(SRGB_TO_XYZ);P3=np.array(P3_TO_XYZ)
M1=np.array([[.4122214708,.5363325363,.0514459929],[.2119034982,.6806995451,.1073969566],[.0883024619,.2817188376,.6299787005]])
M2=np.array([[.2104542553,.793617785,-.0040720468],[1.9779984951,-2.428592205,.4505937099],[.0259040371,.7827717662,-.808675766]])
im1=np.linalg.inv(M1);im2=np.linalg.inv(M2);i_srgb=np.linalg.inv(SRGB);i_p3=np.linalg.inv(P3)
def finite(v,n):
    need(isinstance(v,(list,tuple,np.ndarray)) and len(v)==n,'incorrect vector length')
    a=np.asarray(v,float);need(a.shape==(n,) and np.isfinite(a).all(),'nonfinite color')
    return a
def decode(rgb):
    v=finite(rgb,3)
    return np.sign(v)*np.where(np.abs(v)<=.04045,np.abs(v)/12.92,((np.abs(v)+.055)/1.055)**2.4)
def encode(rgb):
    v=finite(rgb,3)
    return np.sign(v)*np.where(np.abs(v)<=.0031308,12.92*np.abs(v),1.055*np.abs(v)**(1/2.4)-.055)
def oklab(linear):return M2@np.cbrt(M1@finite(linear,3))
def from_lab(lab):return im1@(im2@finite(lab,3))**3
def space(v,source):
    a=finite(v,3)
    if source=='oklab':return from_lab(a)
    need(source in ('srgb','display-p3','linear-srgb') and np.all((0<=a)&(a<=1)),'invalid encoded values or color space')
    if source=='display-p3':return i_srgb@(P3@decode(a))
    return decode(a) if source=='srgb' else a
def gamut(linear,tol=1e-6):return bool(np.all((-tol<=linear)&(linear<=1+tol)))
def clip(linear):return np.clip(linear,0,1)
def relative(linear):return float(np.dot(finite(linear,3),[.2126,.7152,.0722]))
def contrast(fg,bg,source='srgb'):
    a=finite(fg,4);b=finite(bg,4)
    need(np.all((0<=a)&(a<=1)) and np.all((0<=b)&(b<=1)) and b[3]==1,'contrast requires an opaque backdrop')
    front=space(a[:3],source)*a[3]+space(b[:3],source)*(1-a[3]);behind=space(b[:3],source)
    # Color transforms can have negative RGB in sRGB, but Y remains physical.
    hi,lo=sorted([relative(front),relative(behind)],reverse=True)
    return (hi+.05)/(lo+.05)
def measure(q):
    s=q.get('space','srgb');raw=space(q['color'],s);lab=oklab(raw);p3=i_p3@(SRGB@raw)
    r={'linear_srgb':raw.tolist(),'oklab':lab.tolist(),'relative_luminance':relative(raw),
       'srgb_in_gamut':gamut(raw),'display_p3_in_gamut':gamut(p3),
       'srgb_preview_clipped':encode(clip(raw)).tolist()}
    if 'against' in q:
        b=space(q['against'],s);r['delta_e_ok']=float(np.linalg.norm(oklab(b)-lab))
        r['contrast_opaque']=contrast([*q['color'],1],[*q['against'],1],s) if s!='oklab' else None
    if 'foreground' in q:r['contrast_over_background']=contrast(q['foreground'],q['background'],s)
    return r
def managed(raw,untagged=True):
    with Image.open(io.BytesIO(raw)) as im:
        need(im.width*im.height<=2_000_000 and not im.is_animated,'image import budget')
        pr=im.info.get('icc_profile');rgba=im.convert('RGBA');target=ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB'))
        if pr:
            need(len(pr)<=4*1024*1024,'embedded ICC exceeds byte quota')
            native=ImageCms.ImageCmsProfile(io.BytesIO(pr))
            rgb=ImageCms.profileToProfile(rgba.convert('RGB'),native,target,outputMode='RGB',renderingIntent=1)
            rgb.putalpha(rgba.getchannel('A'));rgba=rgb
        else:need(untagged,'untagged input not allowed by this profile')
        f=io.BytesIO();rgba.save(f,format='PNG',icc_profile=target.tobytes())
        return f.getvalue(),{'embedded_icc_source_sha256':sha(pr) if pr else None,'working_profile':'sRGB IEC61966-2.1',
         'source_assumption':None if pr else 'untagged input explicitly assumed sRGB','alpha_preserved':True}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    try:
        need(a.job.stat().st_size<2_000_000,'job byte quota')
        d=json.loads(a.job.read_text());cases=d['samples']
        need(isinstance(d['asset'],str) and 0<len(d['asset'])<=64 and 1<=len(cases)<=2048,'invalid asset or sample budget')
        r={'operation':'art.161','asset':d['asset'],'status':'ok','units':{'oklab':'L 0–1 nominal','relative_luminance':'D65, Y 0–1','contrast':'ratio'}}
        r['samples']=[measure(q) for q in cases];files={}
        if 'image' in d:
            pin=d['image'];s=Path(pin['path']);need(not s.is_absolute() and '..' not in s.parts,'image must be local to job')
            pth=(a.job.resolve().parent/s).resolve();need(pth.is_relative_to(a.job.resolve().parent) and pth.stat().st_size<=24*1024*1024,'invalid image ref')
            raw=pth.read_bytes();need(sha(raw)==pin['sha256'],'image hash mismatch')
            b,n=managed(raw,pin.get('assume_srgb',False));r['color_management']=dict(n,before_sha256=sha(raw),after_sha256=sha(b));files.update({'working-srgb.png':b,'original':raw})
        swatch=np.zeros((16,16*len(cases),4),np.uint8);swatch[:,:,3]=255
        for i,m in enumerate(r['samples']):swatch[:,i*16:(i+1)*16,:3]=np.rint(255*np.array(m['srgb_preview_clipped'])).astype(np.uint8)
        files.update({'preview.png':png(swatch),'report.json':json.dumps(r,ensure_ascii=False,indent=2).encode()});rawzip(a.output,files)
        print(json.dumps({'samples':len(cases),'outside_srgb':sum(not x['srgb_in_gamut'] for x in r['samples'])}))
    except (TypeError,KeyError,ValueError,OSError,ImageCms.PyCMSError) as e:p.exit(2,'Art Colorimetry: '+str(e)+'\n')
if __name__=='__main__':main()
