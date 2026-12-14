"""Deterministic MaxRects/skyline packing with reversible native crops."""
import argparse,io,re,sys,zipfile
from collections import deque
from pathlib import Path
from PIL import Image,ImageChops
from mossrail_document import Workspace,Fault,decode,encode,sha
from mossrail_studio_sprite_replay import source
from mossrail_studio_pixel_layers import extrude,verify_extrusion

ROOT=Path(__file__).resolve().parents[1]
ID=re.compile(r'[a-z][a-z0-9-]{0,48}\Z')
def need(v,msg):
    if not v:raise ValueError(msg)
def exact(v,k):return type(v) is dict and v.keys()==set(k)
def n(x,a,b):return type(x) is int and a<=x<=b
def encode_png(img):
    f=io.BytesIO();img.save(f,format='PNG');return f.getvalue()
def autoslice(im,minimum):
    w,h=im.size;a=im.getchannel('A').tobytes();seen=bytearray(w*h);out=[]
    for p,v in enumerate(a):
        if not v or seen[p]:continue
        seen[p]=1; q=deque([p]);l=r=p%w;t=b=p//w;area=0
        while q:
            j=q.popleft();y,x=divmod(j,w)
            l,t,r,b=min(l,x),min(t,y),max(r,x),max(b,y);area+=1
            for u,v in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
                i=v*w+u
                if 0<=u<w and 0<=v<h and not seen[i] and a[i]:seen[i]=1;q.append(i)
        if area>=minimum:out.append([l,t,r-l+1,b-t+1])
    out.sort(key=lambda x:(x[1],x[0],x[3],x[2]));need(1<=len(out)<=64,'Automatic slicing found none or too many components.')
    return out
def int_bounds(x,im):
    need(type(x) is list and len(x)==4 and all(n(v,0,2048) for v in x),'Crop must use integer xywh.')
    l,t,w,h=x
    need(w>0 and h>0 and l+w<=im.width and t+h<=im.height,'Crop outside original source.')
    return l,t,l+w,t+h
def trim(im):
    # Keep nonzero hidden RGB too, so trim is a reversible byte operation.
    r,g,b,a=im.split()
    bb=ImageChops.lighter(ImageChops.lighter(r,g),ImageChops.lighter(b,a)).getbbox()
    return bb or (0,0,1,1)
def inside(a,b):
    return a[0]>=b[0] and a[1]>=b[1] and a[0]+a[2]<=b[0]+b[2] and a[1]+a[3]<=b[1]+b[3]
def overlaps(a,b):
    return a[0]<b[0]+b[2] and b[0]<a[0]+a[2] and a[1]<b[1]+b[3] and b[1]<a[1]+a[3]
def max_update(free,used):
    pieces=[]
    for x,y,w,h in free:
        f=(x,y,w,h)
        if not overlaps(f,used):pieces.append(f);continue
        a,b,c,d=used
        if a>x:pieces.append((x,y,a-x,h))
        if a+c<x+w:pieces.append((a+c,y,x+w-a-c,h))
        if b>y:pieces.append((x,y,w,b-y))
        if b+d<y+h:pieces.append((x,b+d,w,y+h-b-d))
    p=sorted(set(pieces));need(len(p)<=8192,'MaxRects free space budget exceeded.')
    return [i for i in p if not any(i!=j and inside(i,j) for j in p)]
def pack(entries,dim,mode,pad,ex,allow):
    aw,ah=dim; free=[(0,0,aw,ah)]; sky=[0]*aw;placed=[];boxes=[]
    atlas=Image.new('RGBA',dim)
    for id_,src,cut,meta in sorted(entries,key=lambda x:(-x[2].width*x[2].height,-max(x[2].size),x[0])):
        found=[];routines=[(False,*cut.size)]
        if allow and cut.width!=cut.height:routines.append((True,cut.height,cut.width))
        for rot,W,H in routines:
            w,h=W+2*(pad+ex),H+2*(pad+ex)
            if mode=='maxrects':
                for x,y,f,g in free:
                    if w<=f and h<=g:found.append(((min(f-w,g-h),max(f-w,g-h),y,x,rot),x,y,w,h,rot))
            else:
                for x in range(aw-w+1):
                    if x and sky[x]==sky[x-1]:continue
                    span=sky[x:x+w];y=max(span)
                    if y+h<=ah:found.append(((y+h,sum(y-a for a in span),x,rot),x,y,w,h,rot))
        need(found,'Atlas cannot fit all inflated regions.')
        _,x,y,w,h,rot=min(found);slot=x,y,w,h
        need(not any(overlaps(slot,v) for v in boxes),'Packed slots overlap.')
        boxes.append(slot)
        if mode=='maxrects':free=max_update(free,slot)
        else:sky[x:x+w]=[y+h]*w
        placed_im=cut.transpose(Image.Transpose.ROTATE_270) if rot else cut
        canvas=extrude(placed_im,ex) if ex else placed_im
        atlas.paste(canvas,(x+pad,y+pad));X,Y=x+pad+ex,y+pad+ex
        rect=[X,Y,*placed_im.size]
        if ex:need(verify_extrusion(atlas,rect,ex),'Base-level extrusion differs from exact edge.')
        l,top=meta['trim_origin'];pivot=meta['pivot']
        px,py=pivot[0]-l,pivot[1]-top
        if rot:px,py=cut.height-1-py,px
        rec={**meta,'id':id_,'packed_rect':rect,'slot':list(slot),'rotated_cw':rot,'atlas_pivot':[X+px,Y+py],
             'source_rgba_sha256':sha(src.tobytes())}
        restored=recover(atlas,rec)
        need(restored.tobytes()==src.tobytes(),'Atlas reconstruction differs from original.')
        placed.append(rec)
    return atlas,sorted(placed,key=lambda a:a['id'])
def recover(atlas,d):
    x,y,w,h=d['packed_rect'];im=atlas.crop((x,y,x+w,y+h))
    if d['rotated_cw']:im=im.transpose(Image.Transpose.ROTATE_90)
    out=Image.new('RGBA',tuple(d['source_size']));out.paste(im,tuple(d['trim_origin']));return out
def run(ws,d):
    need(exact(d,('packer','size','padding','extrusion','rotate','trim','inputs')) and d['packer'] in ('maxrects','skyline')
         and type(d['size']) is list and len(d['size'])==2 and all(n(x,8,2048) for x in d['size'])
         and d['size'][0]*d['size'][1]<=2_100_000 and n(d['padding'],0,24) and n(d['extrusion'],0,16)
         and type(d['rotate']) is bool and type(d['trim']) is bool and type(d['inputs']) is list and
         1<=len(d['inputs'])<=24,'Invalid atlas manifest.')
    entries=[];seen=set();pixels=0
    for item in d['inputs']:
        need(exact(item,('id','pin','slicing')) and type(item['id']) is str and ID.fullmatch(item['id']),'Invalid source ID.')
        s=source(ws,item['pin']);sl=item['slicing'];m=sl.get('mode')
        if m=='manual':
            need(exact(sl,('mode','regions')) and type(sl['regions']) is list and 1<=len(sl['regions'])<=64,'Invalid manual slices.')
            regions=sl['regions']
        elif m=='connected':
            need(exact(sl,('mode','min_pixels')) and n(sl['min_pixels'],1,10000) and s.width*s.height<=1048576,
                 'Automatic slices use native alpha connectivity.')
            regions=[{'name':str(i),'rect':bb,'pivot':[bb[2]//2,bb[3]-1]} for i,bb in enumerate(autoslice(s,sl['min_pixels']))]
        else:raise ValueError('Unknown slicer.')
        for r in regions:
            need(exact(r,('name','rect','pivot')) and type(r['name']) is str and 1<=len(r['name'])<=48 and
                 all(c.isascii() and (c.isalnum() or c=='-') for c in r['name']),'Invalid region data.')
            p=r['pivot'];need(type(p) is list and len(p)==2 and all(n(i,-2048,2048) for i in p),'Invalid native pivot.')
            k=item['id']+'-'+r['name'];need(k not in seen,'Duplicate slice ID.');seen.add(k)
            img=s.crop(int_bounds(r['rect'],s));pixels+=img.width*img.height
            need(len(seen)<=80 and pixels<=3*1024*1024,'Slice pixel budget exceeded.')
            t=trim(img) if d['trim'] else (0,0,*img.size);cropped=img.crop(t)
            entries.append((k,img,cropped,{'source_rect':r['rect'],'trim_origin':list(t[:2]),'pivot':p,
                                           'source_size':list(img.size),'slicing':m}))
    atlas,regions=pack(entries,tuple(d['size']),d['packer'],d['padding'],d['extrusion'],d['rotate'])
    # Validate all transparent spacing strips outside the inflated edge belt.
    for v in regions:
        x,y,w,h=v['slot'];e=d['padding']
        for q in ([x,y,x+w,y+e],[x,y+h-e,x+w,y+h],[x,y,x+e,y+h],[x+w-e,y,x+w,y+h]) if e else []:
            need(not atlas.crop(q).getbbox(alpha_only=False),'Padding is not transparent or was overwritten.')
    out=encode_png(atlas)
    return {'schema':'mossrail.creative-atlas/v1','size':d['size'],'packer':d['packer'],'regions':regions,
            'rotated_regions':sum(r['rotated_cw'] for r in regions),'extrusion_px':d['extrusion'],'padding_px':d['padding'],
            'reconstructed_all_rgba':True,'base_level_extrusion_verified':d['extrusion']>0,
            'atlas_sha256':sha(out)},out
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',required=True);p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:r,b=run(w,decode(w.read(a.job,192*1024)[0]))
        if not a.zip:sys.stdout.buffer.write(encode(r));return 0
        f=io.BytesIO()
        with zipfile.ZipFile(f,'w',zipfile.ZIP_DEFLATED) as z:
            for n,v in [('atlas.png',b),('regions.json',encode(r))]:
                i=zipfile.ZipInfo(n);i.compress_type=zipfile.ZIP_DEFLATED;z.writestr(i,v)
        sys.stdout.buffer.write(f.getvalue());return 0
    except (Fault,OSError,ValueError,TypeError,KeyError) as e:p.exit(2,encode(e.data if isinstance(e,Fault) else {'error':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
