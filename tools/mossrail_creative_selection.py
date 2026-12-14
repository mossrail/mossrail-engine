"""MossSelection: soft selections and inverse resampled edits with byte protection."""
import argparse,io,math,sys,zipfile
from collections import deque
from pathlib import Path
from PIL import Image,ImageDraw,ImageFilter,ImageOps
import numpy as np
from mossrail_document import decode,encode,sha
from mossrail_creative_pixel import pixel

KERNELS={'nearest','bilinear','bicubic','lanczos','pixel-aware'}
def need(v,msg):
    if not v:raise ValueError(msg)
def num(v,a,b):return type(v) in (int,float) and math.isfinite(v) and a<=v<=b
def integer(v,a,b):return type(v) is int and a<=v<=b
def shape(v,k):return type(v) is dict and v.keys()==set(k)
def point(v):
    need(type(v) is list and len(v)==2 and all(num(x,-2048,2048) for x in v),'Invalid coordinate.')
    return tuple(v)
def points(v,min_,max_):
    need(type(v) is list and min_<=len(v)<=max_,'Invalid coordinate list.')
    return list(map(point,v))
def byte(x):return round(max(0,min(255,x)))
def mask_expr(root,src,w,h):
    checked=0
    def f(row,depth=0):
        nonlocal checked
        checked+=1
        need(type(row) is dict and 'kind' in row and checked<=48 and depth<=9,'Selection nesting/work limit.')
        k=row['kind']
        if k=='all':need(shape(row,('kind',)),'Bad all mask.');return bytes([255])*(w*h)
        if k in ('rectangle','ellipse','lasso'):
            im=Image.new('L',(w,h))
            if k=='lasso':
                need(shape(row,('kind','points')),'Bad lasso.')
                ImageDraw.Draw(im).polygon(points(row['points'],3,128),fill=255)
            else:
                need(shape(row,('kind','bounds')) and type(row['bounds']) is list and len(row['bounds'])==4
                    and all(integer(v,-2048,2048) for v in row['bounds']),'Bad mask bounds.')
                l,t,r,b=row['bounds'];need(l<r and t<b,'Empty mask bounds.')
                if k=='rectangle':ImageDraw.Draw(im).rectangle((l,t,r-1,b-1),fill=255)
                else:ImageDraw.Draw(im).ellipse((l,t,r-1,b-1),fill=255)
            return im.tobytes()
        if k in ('by-color','wand','channel'):
            if k=='channel':
                need(shape(row,('kind','channel','low','high','soft')) and row['channel'] in ('r','g','b','a')
                     and integer(row['low'],0,255) and integer(row['high'],row['low'],255)
                     and type(row['soft']) is bool,'Bad channel selection.')
                idx='rgba'.index(row['channel'])
                return bytes((p if row['soft'] else 255) if row['low']<=p<=row['high'] else 0 for p in src[idx::4])
            expected=('kind','tolerance','seed' if k=='wand' else 'color')
            need(shape(row,expected) and integer(row['tolerance'],0,510),'Bad color selection.')
            if k=='wand':
                x,y=point(row['seed'])
                need(integer(x,0,w-1) and integer(y,0,h-1),'Wand seed outside image.')
                start=y*w+x;target=src[4*start:4*start+4]
            else:target=pixel(row['color'])
            valid=bytes(int(sum((a-b)**2 for a,b in zip(src[i:i+4],target))<=row['tolerance']**2)
                        for i in range(0,len(src),4))
            if k=='by-color':return bytes(255*v for v in valid)
            found=bytearray(w*h);found[start]=255;queue=deque([start])
            while queue:
                i=queue.popleft();x=i%w;y=i//w
                for px,py in ((x+1,y),(x-1,y),(x,y-1),(x,y+1)):
                    q=py*w+px
                    if 0<=px<w and 0<=py<h and valid[q] and not found[q]:
                        found[q]=255;queue.append(q)
            return bytes(found)
        if k in ('union','intersect','subtract','xor'):
            need(shape(row,('kind','a','b')),'Bad mask operation.')
            a=f(row['a'],depth+1);b=f(row['b'],depth+1)
            return bytes((max(x,y) if k=='union' else min(x,y) if k=='intersect' else
                          max(0,x-y) if k=='subtract' else abs(x-y)) for x,y in zip(a,b))
        if k in ('feather','expand','erode'):
            need(shape(row,('kind','source','radius')) and integer(row['radius'],0,12),'Bad mask filter.')
            m=f(row['source'],depth+1);r=row['radius']
            if not r:return m
            image=Image.frombytes('L',(w,h),m)
            which=ImageFilter.GaussianBlur(r) if k=='feather' else (ImageFilter.MaxFilter(2*r+1) if k=='expand' else ImageFilter.MinFilter(2*r+1))
            pad=3*r if k=='feather' else r
            padded=ImageOps.expand(image,border=pad,fill=0).filter(which)
            return padded.crop((pad,pad,pad+w,pad+h)).tobytes()
        raise ValueError('Unknown selection kind.')
    return f(root)
def bary(p,tri):
    (x,y),(u,v),(s,t)=tri
    den=(v-t)*(x-s)+(s-u)*(y-t)
    if abs(den)<1e-8:return None
    a=((v-t)*(p[0]-s)+(s-u)*(p[1]-t))/den
    b=((t-y)*(p[0]-s)+(x-s)*(p[1]-t))/den
    return a,b,1-a-b
def mapping(t):
    need(type(t) is dict and 'kind' in t,'Bad transform.')
    k=t['kind']
    if k=='rotate-scale':
        need(shape(t,('kind','center','offset','degrees','scale')) and num(t['degrees'],-360,360),'Bad rigid transform.')
        cx,cy=point(t['center']);tx,ty=point(t['offset']);sx,sy=point(t['scale'])
        need(.1<=sx<=10 and .1<=sy<=10,'Scale outside budget.')
        a=math.radians(t['degrees']);co=math.cos(a);si=math.sin(a)
        return lambda x,y:(cx+(co*(x-cx-tx)+si*(y-cy-ty))/sx,cy+(-si*(x-cx-tx)+co*(y-cy-ty))/sy)
    if k=='perspective':
        need(shape(t,('kind','from','to')),'Perspective requires paired quads.')
        src=points(t['from'],4,4);dst=points(t['to'],4,4);m=[];r=[]
        for (x,y),(u,v) in zip(dst,src):
            m.extend([[x,y,1,0,0,0,-x*u,-y*u],[0,0,0,x,y,1,-x*v,-y*v]])
            r.extend((u,v))
        try:c=np.linalg.solve(np.array(m,dtype=float),np.array(r))
        except np.linalg.LinAlgError:raise ValueError('Degenerate perspective quad.') from None
        need(all(math.isfinite(i) and abs(i)<=1e8 for i in c),'Unbounded perspective.')
        def mp(x,y):
            z=c[6]*x+c[7]*y+1
            return None if abs(z)<1e-8 else ((c[0]*x+c[1]*y+c[2])/z,(c[3]*x+c[4]*y+c[5])/z)
        return mp
    if k=='warp':
        need(shape(t,('kind','patches')) and type(t['patches']) is list and 1<=len(t['patches'])<=32,'Bad warp grid.')
        patches=[]
        for p in t['patches']:
            need(shape(p,('from','to')),'Bad warp patch.')
            rows=(points(p['from'],3,3),points(p['to'],3,3))
            need(all(bary(t[0],t) is not None for t in rows),'Degenerate warp triangle.')
            patches.append(rows)
        def mp(x,y):
            for src,dst in patches:
                z=bary((x,y),dst)
                if min(z)>=-1e-8:return tuple(sum(c*p[i] for c,p in zip(z,src)) for i in range(2))
            return x,y
        return mp
    if k=='liquify':
        need(shape(t,('kind','center','drag','radius','strength')) and num(t['radius'],.5,512)
             and num(t['strength'],0,1),'Bad liquify brush.')
        cx,cy=point(t['center']);dx,dy=point(t['drag']);r=t['radius'];strength=t['strength']
        def mp(x,y):
            t=max(0.,1-math.hypot(x-cx,y-cy)/r)
            w=t*t*(3-2*t)*strength
            return x-dx*w,y-dy*w
        return mp
    raise ValueError('Unknown transform.')
def render(src,w,h,sm,dm,t,k):
    mp=mapping(t);out=bytearray(src)
    count=sum(bool(n) for n in dm)
    need(count*(36 if k=='lanczos' else 16 if k=='bicubic' else 4)<=4_194_304,'Transform sample budget exceeded.')
    def p(x,y):
        if not 0<=x<w or not 0<=y<h:return (0.,0.,0.,0.)
        i=y*w+x;k=4*i;a=src[k+3]*sm[i]/65025
        return tuple(v*a/255 for v in src[k:k+3])+(a,)
    def weight(d):
        q=abs(d)
        if k=='bilinear':return max(0,1-q)
        if k=='bicubic':
            if q<1:return 1.5*q**3-2.5*q*q+1
            if q<2:return -.5*q**3+2.5*q*q-4*q+2
            return 0
        if q==0:return 1
        if q>=3:return 0
        return math.sin(math.pi*q)*math.sin(math.pi*q/3)/(math.pi**2*q*q/3)
    def sample(x,y):
        if not math.isfinite(x) or not math.isfinite(y):return (0.,0.,0.,0.)
        if k=='nearest':return p(math.floor(x+.5),math.floor(y+.5))
        if k=='pixel-aware':
            i,j=math.floor(x+.5),math.floor(y+.5)
            c=p(i,j);u=p(i,j-1);l=p(i-1,j);r=p(i+1,j);d=p(i,j+1)
            if u==d or l==r:return c
            a,b=(l if x<i else r),(u if y<j else d)
            return a if a==b else c
        i,j=math.floor(x),math.floor(y);radius={'bilinear':1,'bicubic':2,'lanczos':3}[k]
        out=[0.,0.,0.,0.];total=0.
        for v in range(j-radius+1,j+radius+1):
            for u in range(i-radius+1,i+radius+1):
                q=weight(x-u)*weight(y-v);total+=q
                for i2,x2 in enumerate(p(u,v)):out[i2]+=q*x2
        a=max(0,min(1,out[3]/total if total else 0))
        return (*[max(0,min(a,o/total if total else 0)) for o in out[:3]],a)
    for i,c in enumerate(dm):
        if not c:continue
        xy=mp(i%w,i//w)
        q=sample(*xy) if xy is not None else (0.,0.,0.,0.)
        off=i*4;z=src[off:off+4];a=z[3]/255;u=c/255
        av=q[3]*u+a*(1-u)
        if not av:out[off:off+4]=b'\0'*4
        else:out[off:off+4]=bytes([*(byte((q[n]*u+z[n]/255*a*(1-u))*255/av) for n in range(3)),byte(av*255)])
    return bytes(out)
def run(raw,d):
    need(shape(d,('selection','write_mask','transform','kernel')) and d['kernel'] in KERNELS,'Invalid selection job.')
    with Image.open(io.BytesIO(raw),formats=['PNG']) as h:
        w,h0=h.size;need(1<=w*h0<=262144 and not h.is_animated,'Image exceeds transform budget.');src=h.convert('RGBA').tobytes()
    h=h0;sel=mask_expr(d['selection'],src,w,h);dm=mask_expr(d['write_mask'],src,w,h)
    result=render(src,w,h,sel,dm,d['transform'],d['kernel'])
    diff=[i for i in range(w*h) if result[i*4:i*4+4]!=src[i*4:i*4+4]]
    need(all(dm[i] for i in diff),'Unselected destination changed.')
    keep=lambda raw:b''.join(raw[4*i:4*i+4] for i,v in enumerate(dm) if not v)
    outputs={}
    for group,mode,bytes_ in [('transformed.png','RGBA',result),('selection.png','L',sel),('write-mask.png','L',dm)]:
        a=io.BytesIO();Image.frombytes(mode,(w,h),bytes_).save(a,format='PNG');outputs[group]=a.getvalue()
    return {'schema':'mossrail.mossselection/v1','size':[w,h],'kernel':d['kernel'],'changed_pixels':len(diff),
            'protected_pixels':dm.count(0),'protected_before_sha256':sha(keep(src)),
            'protected_after_sha256':sha(keep(result)),'rgba_sha256':sha(result),
            'soft_destination_pixels':sum(v not in (0,255) for v in dm)},outputs
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input',type=Path,required=True)
    p.add_argument('--job',type=Path,required=True);p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        def read(p,cap):
            with p.open('rb') as f:raw=f.read(cap+1)
            need(len(raw)<=cap,'Input too large.');return raw
        r,fs=run(read(a.input,8*1024*1024),decode(read(a.job,256*1024)))
        if not a.zip:sys.stdout.buffer.write(encode(r));return 0
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
            for k,v in sorted({**fs,'receipt.json':encode(r)}.items()):z.writestr(k,v)
        sys.stdout.buffer.write(b.getvalue());return 0
    except (ValueError,TypeError,KeyError,OSError,RecursionError) as e:p.exit(2,encode({'error':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
