"""MossBrush: reproducible pressure/tilt replay on a bounded sparse raster."""
import argparse
from collections import Counter
from io import BytesIO
import math
from pathlib import Path
from random import Random
import sys
from time import perf_counter_ns
from zipfile import ZipFile,ZIP_DEFLATED
from PIL import Image
from mossrail_document import decode,encode,sha
from mossrail_creative_raster import pd,linear_srgb

TILE=32
BYTES=TILE*TILE*4
GRID=256
KINDS={'pixel','ink','watercolor','mix','eraser'}
MAX_STAMPS=12000
def need(v,s):
    if not v:raise ValueError(s)
def ints(x,a,b):return type(x) is int and a<=x<=b
def exact(d,k):return type(d) is dict and d.keys()==set(k)
def rgb(x):return type(x) is list and len(x)==4 and all(ints(i,0,255) for i in x)
def clip(v,a,b):return max(a,min(b,v))
def quant(v):
    s=sorted(v)
    return {f'p{p}_ns':s[(len(s)*p+99)//100-1] for p in (50,95,99)} if s else {}
def pr_curve(x,c):
    for (u,a),(v,b) in zip(c,c[1:]):
        if x<=v:return a+((b-a)*(x-u)+(v-u)//2)//(v-u)
    return c[-1][1]
def preset(d):
    need(exact(d,('mode','color','diameter','opacity','spacing_256','stabilization','jitter_256',
                  'rotation_deg','symmetry','pressure_curve','texture','velocity_taper'))
         and d['mode'] in KINDS and rgb(d['color']) and ints(d['diameter'],1,48) and ints(d['opacity'],1,255)
         and ints(d['spacing_256'],64,4096) and ints(d['stabilization'],0,950) and ints(d['jitter_256'],0,1024)
         and ints(d['rotation_deg'],-360,360) and d['symmetry'] in ('none','x','y','xy')
         and ints(d['velocity_taper'],0,800),'Invalid MossBrush preset.')
    c=d['pressure_curve'];t=d['texture']
    need(type(c) is list and 2<=len(c)<=16 and all(type(x) is list and len(x)==2 and all(ints(v,0,1024) for v in x) for x in c)
         and c[0][0]==0 and c[-1][0]==1024 and all(p[0]<q[0] for p,q in zip(c,c[1:])),'Invalid pressure response curve.')
    need(t is None or type(t) is list and len(t)==64 and all(ints(i,0,255) for i in t),'Expected a fixed 8×8 texture.')
    return d
def samples(rows,w,h):
    need(type(rows) is list and 2<=len(rows)<=2048,'Stroke requires two or more recorded samples.')
    prev=-1
    for entry in rows:
        need(exact(entry,('ms','x256','y256','pressure','tilt')) and ints(entry['ms'],prev+1,300000)
             and ints(entry['x256'],0,w*GRID-1) and ints(entry['y256'],0,h*GRID-1)
             and ints(entry['pressure'],0,1024) and type(entry['tilt']) is list and len(entry['tilt'])==2
             and all(ints(v,-90,90) for v in entry['tilt']),'Invalid ordered stylus input.')
        prev=entry['ms']
    return rows
def stamp_points(rows,p):
    keep=p['stabilization'];g=p['spacing_256'];sx=rows[0]['x256'];sy=rows[0]['y256']
    remaining=g
    def field(r,x,y,speed):
        return (x,y,r['pressure'],*r['tilt'],speed)
    yield field(rows[0],sx,sy,0)
    prev=rows[0]
    for r in rows[1:]:
        tx=(sx*keep+r['x256']*(1000-keep)+500)//1000
        ty=(sy*keep+r['y256']*(1000-keep)+500)//1000
        dx,dy=tx-sx,ty-sy;dist=math.isqrt(dx*dx+dy*dy)
        speed=dist*1000//(GRID*(r['ms']-prev['ms']))
        basis=(sx,sy,prev['pressure'],*prev['tilt'])
        end=(tx,ty,r['pressure'],*r['tilt'])
        k=remaining
        while k<=dist:
            yield (*[a+(b-a)*k//dist for a,b in zip(basis,end)],speed)
            k+=g
        remaining=k-dist;sx,sy=tx,ty;prev=r
class Board:
    def __init__(self,w,h,max_):
        self.w=w;self.h=h;self.max=max_;self.tiles={};self.peak=0;self.changed=0
    def read(self,x,y):
        t=self.tiles.get((x//TILE,y//TILE))
        if t is None:return (0,0,0,0)
        q=((y%TILE)*TILE+x%TILE)*4
        return tuple(t[q:q+4])
    def write(self,x,y,p):
        key=(x//TILE,y//TILE);t=self.tiles.get(key)
        if t is None:
            if not p[3]:return
            need((len(self.tiles)+1)*BYTES<=self.max,'MossBrush resident tile budget exceeded.')
            t=bytearray(BYTES);self.tiles[key]=t;self.peak=max(self.peak,len(self.tiles)*BYTES)
        q=((y%TILE)*TILE+x%TILE)*4
        if tuple(t[q:q+4])!=p:t[q:q+4]=bytes(p);self.changed+=1
    def png(self,rect):
        x0,y0,x1,y1=rect;out=bytearray()
        for y in range(y0,y1):
            for x in range(x0,x1):
                r,g,b,a=self.read(x,y);out.extend([*(round(255*linear_srgb(i/255)) for i in (r,g,b)),a])
        f=BytesIO();Image.frombytes('RGBA',(x1-x0,y1-y0),bytes(out)).save(f,format='PNG');return f.getvalue()
    def state(self):
        return [{'at':list(k),'rgba8hex':v.hex()} for k,v in sorted(self.tiles.items()) if any(v)]
def dab(b,x,y,press,tilt_x,tilt_y,speed,p):
    mode=p['mode'];strength=pr_curve(press,p['pressure_curve'])
    if not strength:return 0
    base=p['color']; op=p['opacity']*base[3]/255**2*strength/1024
    if mode=='pixel':
        px=clip(x//GRID,0,b.w-1);py=clip(y//GRID,0,b.h-1)
        b.write(px,py,(*base[:3],round(255*op)));return 1
    taper=1-(p['velocity_taper']/1024)*min(speed/1800,1)
    r=max(.45,p['diameter']*.5*(.25+.75*strength/1024)*taper)
    tilt=min(.85,math.hypot(tilt_x,tilt_y)/145)
    angle=math.radians(p['rotation_deg'])+(math.atan2(tilt_y,tilt_x) if tilt else 0.)
    co,si=math.cos(angle),math.sin(angle)
    minor=max(.42,r*(1-.55*tilt));radius=math.ceil(r)+1;cx,cy=x/GRID,y/GRID;bites=0
    mix=b.read(clip(x//GRID,0,b.w-1),clip(y//GRID,0,b.h-1))
    for j in range(max(0,math.floor(cy)-radius),min(b.h,math.floor(cy)+radius+1)):
        for i in range(max(0,math.floor(cx)-radius),min(b.w,math.floor(cx)+radius+1)):
            u,v=i+.5-cx,j+.5-cy;dx=(u*co+v*si)/r;dy=(-u*si+v*co)/minor
            q=math.hypot(dx,dy)
            if q>=1:continue
            old=b.read(i,j);rgba=tuple(x/255 for x in old)
            falloff=min(1.,(1-q)*4)
            if mode=='watercolor':falloff=(1-q)*.34+.14*q*q
            if mode=='mix':falloff*=.46
            if p['texture'] is not None:
                ix=clip(math.floor((dx+1)*4),0,7);iy=clip(math.floor((dy+1)*4),0,7)
                falloff*=p['texture'][iy*8+ix]/255
            a=clip(op*falloff,0,1);pigs=tuple(x/255 for x in base[:3])
            if mode=='mix' and mix[3]:
                pigs=tuple((v+mix[i]/255)/2 for i,v in enumerate(pigs))
            new=pd(rgba,(*pigs,a),'destination-out' if mode=='eraser' else 'source-over','normal')
            if (qalpha:=round(new[3]*255))==0: b.write(i,j,(0,0,0,0))
            else:b.write(i,j,(*[round(x*255) for x in new[:3]],qalpha))
            bites+=1
    return bites
def replay(d):
    need(exact(d,('size','max_tile_bytes','seed','presets','strokes','preview')) and type(d['size']) is list
         and len(d['size'])==2 and all(ints(x,1,8192) for x in d['size'])
         and ints(d['max_tile_bytes'],BYTES,16*1024*1024) and ints(d['seed'],0,2**31-1),'Invalid brush job.')
    w,h=d['size'];shape=d['preview']
    need(type(shape) is list and len(shape)==4 and ints(shape[0],0,w-1) and ints(shape[1],0,h-1)
         and ints(shape[2],shape[0]+1,w) and ints(shape[3],shape[1]+1,h)
         and (shape[2]-shape[0])*(shape[3]-shape[1])<=262144,'Preview exceeds its bounded region.')
    need(type(d['presets']) is dict and 1<=len(d['presets'])<=24 and type(d['strokes']) is list and 1<=len(d['strokes'])<=32,
         'Too many brush profiles or strokes.')
    ps={k:preset(v) for k,v in d['presets'].items()}; b=Board(w,h,d['max_tile_bytes']); records=[];total=0;pixels=0
    for i,stroke in enumerate(d['strokes']):
        need(exact(stroke,('preset','samples')) and stroke['preset'] in ps,'Unknown brush preset.')
        p=ps[stroke['preset']];r=Random(d['seed']^((i+1)*0x9e3779b1));timings=[];moves=0
        ss=samples(stroke['samples'],w,h)
        for x,y,pressure,tx,ty,v in stamp_points(ss,p):
            jitter=p['jitter_256']
            x=clip(x+r.randint(-jitter,jitter),0,w*GRID-1);y=clip(y+r.randint(-jitter,jitter),0,h*GRID-1)
            coords={(x,y,tx,ty)}
            if 'x' in p['symmetry']:coords|={(w*GRID-1-u,g,-a,c) for u,g,a,c in coords}
            if 'y' in p['symmetry']:coords|={(u,h*GRID-1-g,a,-c) for u,g,a,c in coords}
            need(total+len(coords)<=MAX_STAMPS,'Recorded stroke exceeds stamp budget.')
            need(pixels+len(coords)*(p['diameter']+3)**2<=12_000_000,'Recorded stroke exceeds raster work budget.')
            start=perf_counter_ns()
            for u,g,a,c in sorted(coords):dab(b,u,g,pressure,a,c,v,p)
            timings.append(perf_counter_ns()-start);total+=len(coords);moves+=len(coords);pixels+=len(coords)*(p['diameter']+3)**2
        records.append({'preset':stroke['preset'],'mode':p['mode'],'recorded_samples':len(ss),'dab_instances':moves,
                        'latency':quant(timings)})
    state=encode(b.state());art=b.png(shape)
    report={'schema':'mossrail.mossbrush/v1','size':d['size'],'seed':d['seed'],'sparse_tiles':len(b.tiles),
            'resident_tile_payload_peak_bytes':b.peak,'tile_budget_bytes':b.max,'pixel_writes_changed':b.changed,
            'strokes':records,'state_sha256':sha(state),'preview_sha256':sha(art),
            'memory_scope':'Peak RGBA tile backing bytes only; excludes program/allocator overhead.',
            'latency_scope':'Local wall-clock per primary dab including its symmetry instances.'}
    return report,state,art
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',type=Path,required=True);p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with a.job.open('rb') as f:b=f.read(524289)
        need(len(b)<=524288,'Recorded job exceeds file budget.')
        r,s,im=replay(decode(b))
        if not a.zip:sys.stdout.buffer.write(encode(r));return 0
        buf=BytesIO()
        with ZipFile(buf,'w',ZIP_DEFLATED) as z:
            for n,v in [('report.json',encode(r)),('tiles.json',s),('preview.png',im)]:z.writestr(n,v)
        sys.stdout.buffer.write(buf.getvalue())
    except (ValueError,OSError,TypeError,KeyError) as e:p.exit(2,encode({'error':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
