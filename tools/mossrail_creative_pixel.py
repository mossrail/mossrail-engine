"""Integer-grid pixel tools with selection-safe writes and exact audit receipts."""
import argparse
from collections import deque
from io import BytesIO
import re
import sys
from zipfile import ZipFile,ZIP_DEFLATED
from PIL import Image
from mossrail_document import decode,encode,sha

PX=re.compile(r'[0-9a-fA-F]{8}\Z')
CLEAR=bytes(4)
NEAR=((0,-1),(-1,0),(1,0),(0,1))
ALL=tuple((x,y) for x in (-1,0,1) for y in (-1,0,1) if x or y)
BAYER=((0,8,2,10),(12,4,14,6),(3,11,1,9),(15,7,13,5))
def need(x,m):
    if not x:raise ValueError(m)
def integer(x,a,b):return type(x) is int and a<=x<=b
def shape(x,k):return type(x) is dict and x.keys()==set(k)
def pixel(x):
    need(type(x) is str and PX.fullmatch(x),'Expected RRGGBBAA.')
    return bytes.fromhex(x)
def pt(x):
    need(type(x) is list and len(x)==2 and all(integer(i,-2048,2048) for i in x),'Bad integer coordinate.')
    return tuple(x)
def line(a,b):
    x,y=a;p,q=b;dx=abs(p-x);dy=-abs(q-y);sx=1 if x<p else -1;sy=1 if y<q else -1;err=dx+dy
    while True:
        yield x,y
        if (x,y)==(p,q):return
        z=2*err
        if z>=dy:err+=dy;x+=sx
        if z<=dx:err+=dx;y+=sy
def circle(center,r):
    x,y=r,0;err=1-r;cx,cy=center
    while x>=y:
        for a,b in {(x,y),(-x,y),(x,-y),(-x,-y),(y,x),(-y,x),(y,-x),(-y,-x)}:yield cx+a,cy+b
        y+=1
        if err<0:err+=2*y+1
        else:x-=1;err+=2*(y-x)+1
def clean(points):
    # Ordered 4-connected input only: remove a single isolated elbow of
    # a diagonal, retaining the two diagonal endpoints.
    out=[]
    for p in points:
        if out and out[-1]==p:continue
        out.append(p)
        if len(out)<3:continue
        a,b,c=out[-3:]
        if sum(abs(i-j) for i,j in zip(a,b))==sum(abs(i-j) for i,j in zip(b,c))==1 and (
            abs(a[0]-c[0])==abs(a[1]-c[1])==1):out.pop(-2)
    return out
def poly(points,w,h,filled):
    edge={v for a,b in zip(points,points[1:]+points[:1]) for v in line(a,b)}
    if not filled:return edge
    for y in range(max(0,min(q[1] for q in points)),min(h,max(q[1] for q in points)+1)):
        for x in range(max(0,min(q[0] for q in points)),min(w,max(q[0] for q in points)+1)):
            parity=False
            xx,yy=2*x+1,2*y+1
            for (a,b),(c,d) in zip(points,points[1:]+points[:1]):
                a,b,c,d=2*a,2*b,2*c,2*d
                if b>d:a,b,c,d=c,d,a,b
                if b<=yy<d and (xx-a)*(d-b)<(c-a)*(yy-b):parity=not parity
            if parity:edge.add((x,y))
    return edge
def run(d):
    need(shape(d,('size','pixels','selection','commands')) and type(d['size']) is list and len(d['size'])==2
         and all(integer(x,1,512) for x in d['size']),'Invalid pixel job.')
    w,h=d['size'];n=w*h
    need(type(d['pixels']) is list and len(d['pixels'])==n,'Expected explicit native RGBA grid.')
    before=[pixel(x) for x in d['pixels']]; im=list(before)
    need(type(d['selection']) is list and len(d['selection'])==h and all(type(x) is str and len(x)==w and set(x)<=set('01')
         for x in d['selection']),'Selection requires exact binary rows.')
    mask=''.join(d['selection']); need(type(d['commands']) is list and 1<=len(d['commands'])<=24,'Invalid operation count.')
    def valid(x,y):return 0<=x<w and 0<=y<h
    def pos(q):return q[1]*w+q[0]
    def allowed(q):return valid(*q) and mask[pos(q)]=='1'
    def ns(q,up=NEAR):return [(q[0]+i,q[1]+j) for i,j in up if valid(q[0]+i,q[1]+j)]
    def coords(src,mirror,wrap):
        need(mirror in ('none','x','y','xy') and type(wrap) is bool,'Invalid mapping choices.')
        out=set()
        for x,y in src:
            if wrap:x,y=x%w,y%h
            if not valid(x,y):continue
            p={(x,y)}
            if 'x' in mirror:p|={(w-1-u,v) for u,v in p}
            if 'y' in mirror:p|={(u,h-1-v) for u,v in p}
            out|=p
        return sorted(q for q in out if allowed(q))
    def fill(src,p):
        search={p};q=deque([p])
        while q:
            z=q.popleft()
            for i in ns(z):
                if allowed(i) and i not in search and im[pos(i)]==src:search.add(i);q.append(i)
        return search
    receipts=[];work=0
    for d2 in d['commands']:
        need(type(d2) is dict and type(d2.get('op')) is str,'Unknown pixel operation.')
        op=d2['op'];old=im.copy();points=None
        if op in ('pencil','line','circle','polygon'):
            common={'op','color','mirror','wrap'}; k={'pencil':{'points','pixel_perfect'},'line':{'a','b'},
                                                     'circle':{'center','radius'},'polygon':{'points','filled'}}[op]
            need(shape(d2,common|k),'Invalid shape operation fields.');color=pixel(d2['color'])
            if op=='pencil':
                need(type(d2['points']) is list and 1<=len(d2['points'])<=2048 and type(d2['pixel_perfect']) is bool,'Invalid pencil samples.')
                p=[pt(x) for x in d2['points']]
                points=clean(p) if d2['pixel_perfect'] else p
            elif op=='line':points=line(pt(d2['a']),pt(d2['b']))
            elif op=='circle':
                need(integer(d2['radius'],0,512),'Radius outside limits.');points=circle(pt(d2['center']),d2['radius'])
            else:
                need(type(d2['points']) is list and 3<=len(d2['points'])<=32 and type(d2['filled']) is bool,'Invalid polygon.')
                vertices=[pt(x) for x in d2['points']]
                need(n*len(vertices)<=1_400_000,'Polygon exceeds work budget.')
                points=poly(vertices,w,h,d2['filled'])
            for q in coords(points,d2['mirror'],d2['wrap']):im[pos(q)]=color
        elif op=='fill':
            need(shape(d2,('op','seed','mode','color')) and d2['mode'] in ('contiguous','global'),'Invalid fill.')
            q=pt(d2['seed']);need(allowed(q),'Fill seed is outside selection.');src=im[pos(q)]
            region=fill(src,q) if d2['mode']=='contiguous' else {(i%w,i//w) for i,v in enumerate(im) if mask[i]=='1' and v==src}
            c=pixel(d2['color'])
            for q in region:im[pos(q)]=c
        elif op in ('outline','aa'):
            need(shape(d2,('op','color','diagonal')) and type(d2['diagonal']) is bool,'Invalid neighborhood mode.')
            c=pixel(d2['color']);nb=ALL if d2['diagonal'] else NEAR
            for i,v in enumerate(old):
                if mask[i]!='1' or v[3]!=0:continue
                a=sum(old[pos(q)][3]>0 for q in ns((i%w,i//w),nb))
                if a and (op=='outline' or a<len(nb)):
                    im[i]=c if op=='outline' else (*c[:3],(a*c[3]+len(nb)//2)//len(nb))
                    if type(im[i]) is tuple:im[i]=bytes(im[i])
        elif op=='dither':
            need(shape(d2,('op','mode','palette')) and d2['mode'] in ('ordered','diffusion') and
                 type(d2['palette']) is list and 2<=len(d2['palette'])<=16,'Invalid dithering palette.')
            colors=[pixel(x) for x in d2['palette']]
            err={}
            for i,v in enumerate(old):
                x,y=i%w,i//w
                if mask[i]!='1' or not v[3]:continue
                if d2['mode']=='ordered':
                    shift=(BAYER[y%4][x%4]*2-15)*128
                    sig=[u*256+shift for u in v[:3]]
                else:
                    pending=err.pop(i,[0,0,0]);sig=[u*256+e for u,e in zip(v,pending)]
                sig=[max(0,min(255*256,t)) for t in sig]
                c=min(colors,key=lambda b:sum((u-v*256)**2 for u,v in zip(sig,b)))
                im[i]=bytes((*c[:3],v[3]))
                if d2['mode']=='diffusion':
                    for dx,dy,weight in ((1,0,7),(-1,1,3),(0,1,5),(1,1,1)):
                        q=x+dx,y+dy
                        if allowed(q) and old[pos(q)][3]:
                            z=err.setdefault(pos(q),[0,0,0])
                            for j in range(3):z[j]+=(sig[j]-c[j]*256)*weight//16
        elif op=='clusters':need(shape(d2,('op',)),'Unknown cluster fields.')
        else:raise ValueError('Unknown pixel operation.')
        c=0
        for i,(a,b) in enumerate(zip(old,im)):
            if a!=b:need(mask[i]=='1','Protected pixel was changed.');c+=1
        work+=n;need(work<=4_194_304,'Operation work budget exceeded.')
        receipts.append({'operation':op,'changed_pixels':c})
    seen=set();clusters=[]
    for i,v in enumerate(im):
        if not v[3] or i in seen:continue
        seen.add(i);stack=[i];size=0;lo=[i%w,i//w];hi=lo.copy()
        while stack:
            j=stack.pop();size+=1;p=j%w,j//w
            lo=[min(a,b) for a,b in zip(lo,p)];hi=[max(a,b) for a,b in zip(hi,p)]
            for q in ns(p):
                b=pos(q)
                if b not in seen and im[b]==v:seen.add(b);stack.append(b)
        clusters.append({'rgba':v.hex(),'pixels':size,'bbox':[lo[0],lo[1],hi[0]+1,hi[1]+1]})
    rb=b''.join(im);untouched=lambda a:b''.join(p for i,p in enumerate(a) if mask[i]=='0')
    return {'schema':'mossrail.mosspixel/v1','size':[w,h],'commands':receipts,'clusters':clusters,
            'protected_pixels':mask.count('0'),'protected_before_sha256':sha(untouched(before)),
            'protected_after_sha256':sha(untouched(im)),'rgba_sha256':sha(rb)},rb
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',required=True);p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with open(a.job,'rb') as f:b=f.read(4*1024*1024+1)
        need(len(b)<=4*1024*1024,'Job too large.');r,raw=run(decode(b))
        if not a.zip:sys.stdout.buffer.write(encode(r));return 0
        png=BytesIO();Image.frombytes('RGBA',tuple(r['size']),raw).save(png,format='PNG')
        buf=BytesIO()
        with ZipFile(buf,'w',ZIP_DEFLATED) as z:
            for k,v in [('review.json',encode(r)),('pixels.rgba',raw),('preview.png',png.getvalue())]:z.writestr(k,v)
        sys.stdout.buffer.write(buf.getvalue())
    except (ValueError,OSError,KeyError,TypeError) as e:p.exit(2,encode({'error':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
