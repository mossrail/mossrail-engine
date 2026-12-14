"""MossColor: bounded indexed PNGs, perceptual palette quantization and profiles."""
import argparse,colorsys,io,re,sys,zipfile
from collections import Counter,defaultdict
from functools import lru_cache
from pathlib import Path
from PIL import Image,ImageCms
from mossrail_document import decode,encode,sha

HEX=re.compile(r'[0-9a-fA-F]{6}\Z')
ALG={'median-cut','k-means','octree'}
def need(v,msg):
    if not v:raise ValueError(msg)
def exact(v,k):return type(v) is dict and v.keys()==set(k)
def integer(x,a,b):return type(x) is int and a<=x<=b
def color(x):
    need(type(x) is str and HEX.fullmatch(x),'Expected six RGB hex digits.')
    return tuple(bytes.fromhex(x))
def hx(x):return bytes(x).hex()
def linear(v):return v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4
def srgb(v):return 12.92*v if v<=.0031308 else 1.055*(v**(1/2.4))-.055
def as8(v):return round(255*min(1,max(0,srgb(v))))
def matrix(m,v):return tuple(sum(a*b for a,b in zip(row,v)) for row in m)
SRGB_TO_XYZ=((.4124564,.3575761,.1804375),(.2126729,.7151522,.0721750),(.0193339,.1191920,.9503041))
P3_TO_XYZ=((.48657095,.26566769,.19821729),(.22897456,.69173852,.07928691),(0,.04511338,1.04394437))
XYZ_TO_SRGB=((3.2404542,-1.5371385,-.4985314),(-.9692660,1.8760108,.0415560),(.0556434,-.2040259,1.0572252))
def gamut_p3_rgb(v):
    ll=matrix(XYZ_TO_SRGB,matrix(P3_TO_XYZ,tuple(linear(x/255) for x in v)))
    return tuple(as8(x) for x in ll), any(x<-.00001 or x>1.00001 for x in ll)
@lru_cache(maxsize=16384)
def perceptual(v,metric):
    r,g,b=(linear(x/255) for x in v)
    if metric=='lab':
        xyz=matrix(SRGB_TO_XYZ,(r,g,b))
        def curve(x):return x**(1/3) if x>(6/29)**3 else x/(3*(6/29)**2)+4/29
        x,y,z=(curve(a/u) for a,u in zip(xyz,(.95047,1.,1.08883)))
        return (116*y-16,500*(x-y),200*(y-z))
    l,m,s=(x**(1/3) for x in matrix(((.4122214708,.5363325363,.0514459929),
        (.2119034982,.6806995451,.1073969566),(.0883024619,.2817188376,.6299787005)),(r,g,b)))
    return tuple(x*100 for x in matrix(((.2104542553,.7936177850,-.0040720468),
        (1.9779984951,-2.4285922050,.4505937099),(.0259040371,.7827717662,-.8086757660)),(l,m,s)))
def delta(a,b,metric):
    return sum((v-u)**2 for v,u in zip(perceptual(a,metric),perceptual(b,metric)))
def weighted(rows):
    n=sum(w for _,w in rows)
    return tuple(round(sum(v[i]*w for v,w in rows)/n) for i in range(3))
def median_boxes(rows,n):
    if not rows or not n:return []
    boxes=[rows]
    for _ in range(n-1):
        idx,maxspread,dim=-1,-1,-1
        for i,box in enumerate(boxes):
            if len(box)<2:continue
            r=[max(v[k] for v,_ in box)-min(v[k] for v,_ in box) for k in range(3)]
            if max(r)>maxspread:idx,maxspread,dim=i,max(r),r.index(max(r))
        if idx<0:break
        box=sorted(boxes.pop(idx),key=lambda e:(e[0][dim],e[0]))
        mid=sum(w for _,w in box)/2;s=0;j=0
        while s<mid and j<len(box)-1:s+=box[j][1];j+=1
        boxes.extend([box[:max(1,j)],box[max(1,j):]])
    return [weighted(box) for box in boxes]
def quantize(h,n,alg,metric):
    source=sorted(h.items())
    if not source or not n:return []
    if len(source)<=n:return [v for v,_ in source]
    if alg=='median-cut':return median_boxes(source,n)
    if alg=='octree':
        for depth in range(8,-1,-1):
            bins=defaultdict(list)
            for c,w in source:bins[tuple(x>>(8-depth) for x in c)].append((c,w))
            if len(bins)<=n:return [weighted(bins[k]) for k in sorted(bins)]
    need(n<=64 and len(source)<=4096,'K-means accepts at most 64 centers and 4096 unique colors.')
    centers=median_boxes(source,n)
    for _ in range(8):
        groups=[[] for _ in centers]
        for c,w in source:
            i=min(range(len(centers)),key=lambda i:(delta(c,centers[i],metric),i))
            groups[i].append((c,w))
        new=[weighted(group) if group else centers[i] for i,group in enumerate(groups)]
        if new==centers:break
        centers=new
    return centers
def convert(raw,mode):
    with Image.open(io.BytesIO(raw),formats=['PNG']) as src:
        w,h=src.size;need(w*h<=524288 and not src.is_animated,'Standalone PNG exceeds budget or is animated.')
        rgba=src.convert('RGBA');icc=src.info.get('icc_profile')
    alpha=rgba.getchannel('A');need(set(alpha.getdata())<=set((0,255)),'Indexed mode requires binary transparency.')
    report={'source':mode,'clipped_pixels':0,'icc_transform':False}
    if mode=='embedded-icc':
        need(type(icc) is bytes and 128<=len(icc)<=524288,'Missing or oversized embedded ICC profile.')
        out=ImageCms.profileToProfile(rgba.convert('RGB'),ImageCms.getOpenProfile(io.BytesIO(icc)),
                      ImageCms.createProfile('sRGB'),outputMode='RGB').convert('RGBA')
        out.putalpha(alpha);rgba=out;report['icc_transform']=True
    elif mode=='display-p3':
        data=[]
        for r,g,b,a in rgba.getdata():
            c,hit=gamut_p3_rgb((r,g,b));report['clipped_pixels']+=bool(a and hit);data.append((*c,a))
        rgba.putdata(data)
    return rgba,report
def adjustments(p,locks,d):
    p=list(p)
    n=len(p)
    need(integer(d['hue_deg'],-360,360),'Hue range is ±360 degrees.')
    if d['hue_deg']:
        for i,c in enumerate(p):
            if i==0 or i in locks:continue
            a,b,s=colorsys.rgb_to_hls(*(v/255 for v in c))
            p[i]=tuple(round(255*u) for u in colorsys.hls_to_rgb((a+d['hue_deg']/360)%1,b,s))
    need(type(d['ramps']) is list and len(d['ramps'])<=16,'Invalid ramps.')
    for ran in d['ramps']:
        need(exact(ran,('slots','from','to')) and type(ran['slots']) is list and 2<=len(ran['slots'])<=32
             and len(set(ran['slots']))==len(ran['slots']) and all(integer(i,1,n-1) and i not in locks for i in ran['slots']),
             'A ramp targets protected or missing indices.')
        a,b=color(ran['from']),color(ran['to']);count=len(ran['slots'])-1
        for j,i in enumerate(ran['slots']):p[i]=tuple(as8((linear(u/255)*(count-j)+linear(v/255)*j)/count) for u,v in zip(a,b))
    return p
def contrast(a,b):
    yy=lambda v:sum(k*linear(x/255) for k,x in zip((.2126,.7152,.0722),v))
    lo,hi=sorted((yy(a),yy(b)));return (hi+.05)/(lo+.05)
def run(raw,cfg):
    need(exact(cfg,('algorithm','metric','colors','locked','forbidden','input_space','hue_deg','ramps','remap','contrast'))
         and cfg['algorithm'] in ALG and cfg['metric'] in ('lab','oklab') and integer(cfg['colors'],2,256)
         and cfg['input_space'] in ('srgb','display-p3','embedded-icc'),'Invalid MossColor options.')
    im,profile=convert(raw,cfg['input_space'])
    pix=list(im.getdata());hist=Counter(p[:3] for p in pix if p[3])
    need(len(hist)<=16384,'Color inventory exceeds 16384 distinct opaque samples.')
    need(type(cfg['locked']) is list and len(cfg['locked'])<cfg['colors'] and
         type(cfg['forbidden']) is list and len(cfg['forbidden'])<=256,'Invalid palette constraints.')
    locked=list(map(color,cfg['locked']));no=set(map(color,cfg['forbidden']))
    need(len(set(locked))==len(locked) and not set(locked)&no,'A lock is duplicated or forbidden.')
    slots=cfg['colors']-1
    free=hist.copy()
    for c in (*locked,*no):free.pop(c,None)
    candidate=locked+quantize(free,slots-len(locked),cfg['algorithm'],cfg['metric'])
    opaque=[]
    for c in candidate:
        if c not in no and c not in opaque:opaque.append(c)
    if hist and not opaque:raise ValueError('No allowed color available.')
    palette=[(0,0,0),*opaque];lock_ids=set(range(1,len(locked)+1))
    metric=cfg['metric']
    look={c:min(range(1,len(palette)),key=lambda i:(delta(c,palette[i],metric),i)) for c in hist}
    base_idx=bytes(look[p[:3]] if p[3] else 0 for p in pix)
    palette=adjustments(palette,lock_ids,cfg)
    need(not set(palette[1:])&no,'A palette transform introduced a forbidden color.')
    need(type(cfg['remap']) is list and len(cfg['remap'])<=256,'Invalid remap.')
    index_map=list(range(len(palette)));seen=set()
    for rr in cfg['remap']:
        need(type(rr) is list and len(rr)==2 and all(integer(x,1,len(palette)-1) for x in rr)
             and rr[0] not in lock_ids and rr[0] not in seen,'Cannot remap a transparent, repeated, or locked source slot.')
        index_map[rr[0]]=rr[1];seen.add(rr[0])
    indexes=bytes(index_map[i] for i in base_idx)
    need(type(cfg['contrast']) is list and len(cfg['contrast'])<=16,'Invalid contrast-pair count.')
    scores=[]
    for p in cfg['contrast']:
        need(type(p) is list and len(p)==2 and all(integer(i,1,len(palette)-1) for i in p),'Contrast requires two opaque palette slots.')
        scores.append({'slots':p,'ratio':round(contrast(palette[p[0]],palette[p[1]]),5)})
    indexed=Image.frombytes('P',im.size,indexes)
    indexed.putpalette(bytes(x for c in palette for x in c)+b'\x00'*(768-3*len(palette)))
    out=io.BytesIO()
    icc=ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
    indexed.save(out,format='PNG',transparency=0,icc_profile=icc)
    b=out.getvalue()
    with Image.open(io.BytesIO(b)) as i:
        need(i.mode=='P' and i.tobytes()==indexes and i.info.get('transparency')==0,'Index/alpha round trip failed.')
        need(all(tuple(i.getpalette()[j*3:j*3+3])==palette[j] for j in range(len(palette))),'Palette round trip failed.')
    errors=[math_distance(c,palette[index_map[look[c]]],metric) for c in hist]
    r={'schema':'mossrail.mosscolor/v1','algorithm':cfg['algorithm'],'metric':metric,'size':list(im.size),
       'palette':['00000000',*[hx(c)+'ff' for c in opaque]],'output_palette':['00000000',*[hx(c)+'ff' for c in palette[1:]]],
       'locked_slots':sorted(lock_ids),'index_sha256':sha(indexes),'transparent_pixels':indexes.count(0),
       'png_roundtrip':True,'forbidden_colors_emitted':0,'profile':profile,'srgb_icc_bytes':len(icc),
       'max_perceptual_distance':round(max(errors,default=0),5),'contrast':scores}
    return r,b,indexes
def math_distance(c,d,m):return delta(c,d,m)**.5
def read(p,lim):
    with p.open('rb') as f:b=f.read(lim+1)
    need(len(b)<=lim,'Asset exceeds read budget.')
    return b
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input',type=Path,required=True)
    p.add_argument('--palette',type=Path,required=True);p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        r,b,ids=run(read(a.input,8*1024*1024),decode(read(a.palette,128*1024)))
        if not a.zip:sys.stdout.buffer.write(encode(r));return 0
        f=io.BytesIO()
        with zipfile.ZipFile(f,'w',zipfile.ZIP_DEFLATED) as z:
            for n,v in [('report.json',encode(r)),('indexed.png',b),('indexes.u8',ids)]:z.writestr(n,v)
        sys.stdout.buffer.write(f.getvalue());return 0
    except (OSError,ValueError,TypeError,KeyError,ImageCms.PyCMSError) as e:p.exit(2,encode({'error':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
