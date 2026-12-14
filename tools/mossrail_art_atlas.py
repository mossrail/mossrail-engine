"""Pack approved source PNG crops without drawing or resampling."""
import hashlib
from io import BytesIO
import re
from PIL import Image
from mossrail_document import Fault

FIELDS={'id','x','y','w','h','duration'}
ID=re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z')
BYTES=16*1024*1024
PIXELS=3*1024*1024

def need(ok,msg,code='MR_ART_ATLAS'):
    if not ok:
        raise Fault(code,msg)
def integer(x,a,b):
    return type(x) is int and a<=x<=b
def dimensions(w,h):
    need(integer(w,1,4096) and integer(h,1,4096) and w*h<=PIXELS,'Atlas dimensions exceed the pixel budget.')
def image(data):
    need(type(data) is bytes and 8<=len(data)<=BYTES and data.startswith(b'\x89PNG\r\n\x1a\n'),'Expected bounded PNG source.')
    try:
        with Image.open(BytesIO(data),formats=['PNG']) as decoded:
            dimensions(*decoded.size)
            need(getattr(decoded,'n_frames',1)==1,'Animated PNG is not a static source atlas.')
            return decoded.convert('RGBA')
    except (OSError,ValueError,Image.DecompressionBombError):
        raise Fault('MR_ART_ATLAS','Cannot decode PNG input.') from None
def rows(items,size):
    need(type(items) is list and 1<=len(items)<=128,'Expected bounded atlas frame records.')
    w,h=size;seen=set();pixels=0
    for r in items:
        need(type(r) is dict and r.keys()==FIELDS and type(r['id']) is str and ID.fullmatch(r['id'])
             and r['id'] not in seen,'Invalid atlas frame ID or fields.')
        x,y,dx,dy=(r[k] for k in ('x','y','w','h'))
        need(integer(x,0,w-1) and integer(y,0,h-1) and integer(dx,1,w-x) and integer(dy,1,h-y)
             and integer(r['duration'],1,60000),'Atlas crop or duration lies outside bounds.')
        seen.add(r['id']);pixels+=dx*dy
        need(pixels<=PIXELS,'Atlas crops exceed pixel budget.')
    return [dict(r) for r in items]
def bounds(r):
    return r['x'],r['y'],r['x']+r['w'],r['y']+r['h']
def atlas(png,slices,columns):
    source=image(png);items=rows(slices,source.size)
    need(integer(columns,1,len(items)),'Columns exceed frame count.')
    cw=max(t['w'] for t in items);ch=max(t['h'] for t in items)
    size=[cw*columns,ch*((len(items)+columns-1)//columns)]
    dimensions(*size)
    dest=Image.new('RGBA',tuple(size));placed=[]
    for i,r in enumerate(items):
        x,y=i%columns*cw,i//columns*ch
        dest.paste(source.crop(bounds(r)),(x,y))
        placed.append({**r,'x':x,'y':y})
    out=BytesIO();dest.save(out,format='PNG')
    raw=out.getvalue()
    need(len(raw)<=BYTES,'PNG atlas exceeds output byte cap.')
    return {'png':raw,'records':placed,'size':size}
def verify(atlas_png,records,source_png,source_slices):
    src,dst=image(source_png),image(atlas_png)
    actual=rows(records,dst.size);original={r['id']:r for r in rows(source_slices,src.size)}
    need(original.keys()=={r['id'] for r in actual},'Source and atlas IDs differ.','MR_ART_ATLAS_MISMATCH')
    seen=[];evidence=[]
    for r in actual:
        prior=original[r['id']]
        need(all(r[k]==prior[k] for k in ('w','h','duration')),'Frame size or duration differs.','MR_ART_ATLAS_MISMATCH')
        x,y,a,b=bounds(r)
        need(not any(x<ax and ax0<a and y<ay and ay0<b for ax0,ay0,ax,ay in seen),'Atlas rectangle overlaps.','MR_ART_ATLAS_MISMATCH')
        seen.append((x,y,a,b))
        tile=dst.crop((x,y,a,b));raw=tile.tobytes()
        need(raw==src.crop(bounds(prior)).tobytes(),'Atlas pixels differ from RGBA source.','MR_ART_ATLAS_MISMATCH')
        alpha=tile.getchannel('A').getbbox()
        evidence.append({'id':r['id'],'pixels':r['w']*r['h'],'rgba_sha256':hashlib.sha256(raw).hexdigest(),
                         'alpha_bounds':list(alpha) if alpha else None})
    return {'exact':True,'frames':evidence,'pixels':sum(r['pixels'] for r in evidence),
            'atlas_sha256':hashlib.sha256(atlas_png).hexdigest(),'source_sha256':hashlib.sha256(source_png).hexdigest()}
