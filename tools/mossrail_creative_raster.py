"""Sparse copy-on-write linear raster layers with bounded local persistence."""
import argparse
import io
import math
import struct
import sys
import zipfile
from pathlib import Path
from PIL import Image
from mossrail_document import decode,encode,sha

SCHEMA='mossrail.sparse-raster/v1'
T=16
C=T*T
ZERO=(0.,0.,0.,0.)
MODES={'normal','multiply','screen','add'}
PD={'source-over','source-in','source-out','source-atop','destination-over','destination-in',
    'destination-out','destination-atop','copy','xor','clear','plus'}
KINDS={'raster','group','adjustment','reference'}
LIMIT=32*1024*1024
def need(ok,msg):
    if not ok:raise ValueError(msg)
def exact(x,k):return type(x) is dict and x.keys()==set(k)
def measure(n):return type(n) in (float,int) and math.isfinite(n)
def unit(n):return measure(n) and 0<=n<=1
def rgba(a):return type(a) in (list,tuple) and len(a)==4 and all(unit(v) for v in a)
def uint(n,a,b):return type(n) is int and a<=n<=b
def norm(x,depth):
    need(unit(x),'Channel outside linear sample range.')
    if depth==32:return struct.unpack('<f',struct.pack('<f',x))[0]
    m=(1<<depth)-1
    return round(x*m)/m
def qpixel(x,depth):
    need(rgba(x),'Invalid straight linear RGBA.')
    return tuple(norm(v,depth) for v in x)
def clamp(v):return max(0.,min(1.,v))
def pd(dst,src,op,mode):
    ab,as_=dst[3],src[3]
    if op=='clear':return ZERO
    if op=='copy':return src if as_ else ZERO
    if not as_ and op in ('source-over','source-atop','destination-over','destination-out','xor','plus'):
        return dst if ab else ZERO
    if not ab and op in ('source-over','source-out','destination-over','destination-atop','xor','plus'):
        return src if as_ else ZERO
    choices={'source-over':(1,1-as_),'source-in':(ab,0),'source-out':(1-ab,0),'source-atop':(ab,1-as_),
             'destination-over':(1-ab,1),'destination-in':(0,as_),'destination-out':(0,1-as_),
             'destination-atop':(1-ab,as_),'xor':(1-ab,1-as_),'plus':(1,1)}
    fa,fb=choices[op]; a=fa*as_+fb*ab;outa=clamp(a)
    if not outa:return ZERO
    def blend(b,s):
        if mode=='multiply':return b*s
        if mode=='screen':return b+s-b*s
        if mode=='add':return clamp(b+s)
        return s
    c=[clamp((as_*fa*((1-ab)*sv+ab*blend(bv,sv))+ab*fb*bv)/outa)
       for bv,sv in zip(dst[:3],src[:3])]
    return (*c,outa)
def parse_tiles(raw,w,h,depth,fmt,palette=False):
    need(type(raw) is list and len(raw)<=((w+T-1)//T)*((h+T-1)//T),'Too many sparse tiles.')
    out={}
    for x in raw:
        need(exact(x,('at','samples')) and type(x['at']) is list and len(x['at'])==2
             and uint(x['at'][0],0,(w-1)//T) and uint(x['at'][1],0,(h-1)//T)
             and tuple(x['at']) not in out and type(x['samples']) is list and len(x['samples'])==C,'Invalid sparse tile.')
        key=tuple(x['at']);p=x['samples']
        if fmt=='rgba':p=tuple(qpixel(v,depth) for v in p)
        elif fmt=='index':
            need(all(uint(v,0,palette-1) for v in p),'Bad palette index.');p=tuple(p)
        else:
            need(all(unit(v) for v in p),'Invalid mask coverage.');p=tuple(norm(v,depth) for v in p)
        out[key]=p
    return out
def emit_tiles(ts):
    return [{'at':list(k),'samples':list(v)} for k,v in sorted(ts.items())]
def prop(l):
    return {k:(dict(l[k]) if k=='adjust' and type(l[k]) is dict else l[k])
            for k in ('id','kind','format','blend','pd','opacity','clip','alpha_lock','visible','adjust')}
def linear_srgb(x):
    return 12.92*x if x<=.0031308 else 1.055*x**(1/2.4)-.055
class Raster:
    """Detached raster model. Layer maps copy on edit; immutable tile tuples share."""
    def __init__(self,d):
        need(exact(d,('schema','size','depth','palette','layers')) and d['schema']==SCHEMA and
             type(d['size']) is list and len(d['size'])==2 and all(uint(v,1,1024) for v in d['size'])
             and d['depth'] in (8,16,32),'Invalid layered canvas header.')
        self.w,self.h=d['size'];self.depth=d['depth'];self.cache={}
        need(type(d['palette']) is list and 1<=len(d['palette'])<=256,'Palette size outside bounds.')
        self.palette=tuple(qpixel(v,self.depth) for v in d['palette'])
        need(self.palette[0]==ZERO and len(set(self.palette))==len(self.palette),'Index 0 must be transparent; no duplicates.')
        self.ids=set();used=0
        def layers(rows,level):
            nonlocal used
            need(type(rows) is list and len(rows)<=32 and level<=6,'Layer nesting or count exceeded.')
            result=[]
            for l in rows:
                used+=1;need(used<=48,'Document has more than 48 total layers.')
                need(exact(l,('id','kind','format','tiles','mask','blend','pd','opacity','clip','alpha_lock','visible','adjust','children'))
                  and type(l['id']) is str and 1<=len(l['id'])<=48 and l['id'].isascii() and l['id'] not in self.ids
                  and l['kind'] in KINDS and l['format'] in ('rgba','index') and l['blend'] in MODES and l['pd'] in PD
                  and unit(l['opacity']) and all(type(l[k]) is bool for k in ('clip','alpha_lock','visible')),'Invalid layer controls.')
                self.ids.add(l['id']);r=prop(l)
                r['mask']=parse_tiles(l['mask'],self.w,self.h,self.depth,'mask') if l['mask'] is not None else None
                if l['kind'] in ('raster','reference'):
                    need(l['adjust'] is None and l['children']==[],'Only group layers may have children.')
                    r['tiles']=parse_tiles(l['tiles'],self.w,self.h,self.depth,l['format'],len(self.palette));r['children']=()
                elif l['kind']=='group':
                    need(l['tiles']==[] and l['adjust'] is None,'Group stores children, not pixels.')
                    r['tiles']={};r['children']=layers(l['children'],level+1)
                else:
                    g=l['adjust']
                    need(l['children']==[] and l['tiles']==[] and exact(g,('gain','offset')) and
                         all(measure(g[k]) and -4<=g[k]<=4 for k in g),'Invalid linear adjustment.')
                    r['tiles']={};r['children']=()
                result.append(r)
            return tuple(result)
        self.layers=layers(d['layers'],0)
    def to_dict(self):
        def serial(rows):
            return [{**prop(l),'tiles':emit_tiles(l['tiles']),
                     'mask':None if l['mask'] is None else emit_tiles(l['mask']),'children':serial(l['children'])} for l in rows]
        return {'schema':SCHEMA,'size':[self.w,self.h],'depth':self.depth,'palette':self.palette,'layers':serial(self.layers)}
    def snapshot(self):
        x=object.__new__(Raster);x.__dict__={**self.__dict__,'cache':dict(self.cache)};return x
    def edit(self,changes):
        need(type(changes) is list and 1<=len(changes)<=64,'Invalid edit batch.')
        fresh=self.snapshot()
        for e in changes:
            need(exact(e,('layer','x','y','value')) and uint(e['x'],0,self.w-1) and uint(e['y'],0,self.h-1),'Edit outside canvas.')
            found=False;key=(e['x']//T,e['y']//T);at=(e['y']%T)*T+e['x']%T
            def update(ls):
                nonlocal found
                out=[]
                for l in ls:
                    if l['id']==e['layer']:
                        need(l['kind']=='raster','Only writable raster layers accept pixel edits.');found=True
                        index=l['format']=='index';base=0 if index else ZERO
                        tile=l['tiles'].get(key,(base,)*C)
                        if index:
                            need(uint(e['value'],0,len(self.palette)-1),'Palette index outside range.');v=e['value']
                            if l['alpha_lock']:
                                a,b=self.palette[tile[at]][3],self.palette[v][3]
                                if not a or a!=b:v=tile[at]
                        else:
                            v=qpixel(e['value'],self.depth)
                            if l['alpha_lock']:v=(*v[:3],tile[at][3]) if tile[at][3] else tile[at]
                        if tile[at]!=v:
                            new=dict(l['tiles']);value=tile[:at]+(v,)+tile[at+1:]
                            if all(x==base for x in value):new.pop(key,None)
                            else:new[key]=value
                            l={**l,'tiles':new}
                            for b in (False,True):fresh.cache.pop((key,b),None)
                    elif l['children']:
                        patched=update(l['children'])
                        if patched!=l['children']:l={**l,'children':patched}
                    out.append(l)
                return tuple(out)
            fresh.layers=update(fresh.layers);need(found,'Unknown edit layer.')
        return fresh
    def tile(self,k,reference=False):
        need(type(k) is tuple and len(k)==2 and uint(k[0],0,(self.w-1)//T) and uint(k[1],0,(self.h-1)//T),
             'Tile outside canvas.')
        ck=(k,reference)
        if ck in self.cache:return self.cache[ck],True
        def resolved(ls):
            result=(ZERO,)*C;base=(0.,)*C
            for l in ls:
                if not l['visible'] or (l['kind']=='reference' and not reference):continue
                if l['kind']=='group':src=resolved(l['children'])
                elif l['kind']=='adjustment':src=None
                elif k not in l['tiles'] and l['pd'] in ('source-over','source-atop','destination-over','destination-out','xor','plus'):
                    if not l['clip']:base=(0.,)*C
                    continue
                elif l['format']=='index':src=tuple(self.palette[i] for i in l['tiles'].get(k,(0,)*C))
                else:src=l['tiles'].get(k,(ZERO,)*C)
                mask=(1.,)*C if l['mask'] is None else l['mask'].get(k,(0.,)*C)
                amounts=[mask[i]*l['opacity']*(base[i] if l['clip'] else 1.) for i in range(C)]
                if src is None:
                    g=l['adjust']
                    result=tuple((*[v+(clamp(v*g['gain']+g['offset'])-v)*amounts[i] for v in p[:3]],p[3])
                                 if p[3] else ZERO for i,p in enumerate(result))
                    continue
                src=tuple((*p[:3],p[3]*amounts[i]) for i,p in enumerate(src))
                result=tuple(pd(a,b,l['pd'],l['blend']) for a,b in zip(result,src))
                if not l['clip']:base=tuple(p[3] for p in src)
            return result
        v=tuple(qpixel(p,self.depth) for p in resolved(self.layers))
        self.cache[ck]=v;return v,False
    def preview(self,reference=False):
        out=bytearray(self.w*self.h*4);hits=0;dirty=0
        for ty in range((self.h+T-1)//T):
            for tx in range((self.w+T-1)//T):
                rows,hit=self.tile((tx,ty),reference);hits+=int(hit);dirty+=int(not hit)
                for j,p in enumerate(rows):
                    x=tx*T+j%T;y=ty*T+j//T
                    if x<self.w and y<self.h:
                        q=4*(y*self.w+x)
                        out[q:q+4]=bytes([*(round(clamp(linear_srgb(v))*255) for v in p[:3]),round(255*p[3])])
        return bytes(out),{'reused_tiles':hits,'recomposited_tiles':dirty}
def read(file):
    with Path(file).open('rb') as f:
        b=f.read(LIMIT+1);need(len(b)<=LIMIT,'Input max 32 MiB.');return decode(b)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--document',required=True);p.add_argument('--edit')
    p.add_argument('--with-reference',action='store_true');p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        doc=Raster(read(a.document))
        if a.edit:
            doc.preview(a.with_reference)
            doc=doc.edit(read(a.edit))
        b,stats=doc.preview(a.with_reference);d=encode(doc.to_dict())
        r={**stats,'schema':SCHEMA,'document_sha256':sha(d),'preview_srgb_rgba8_sha256':sha(b),
           'linear_depth':doc.depth,'dimensions':[doc.w,doc.h],'reference_visible':a.with_reference}
        if not a.zip:sys.stdout.buffer.write(encode(r));return 0
        buf=io.BytesIO();im=io.BytesIO();Image.frombytes('RGBA',(doc.w,doc.h),b).save(im,format='PNG')
        with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
            for k,v in [('document.json',d),('preview.png',im.getvalue()),('receipt.json',encode(r))]:z.writestr(k,v)
            if doc.w<=128 and doc.h<=128:
                z.writestr('moss-canvas.json',encode({'schema':'mossrail.creative-core/v1','workspace':'2d','active':'canvas',
                         'documents':{'canvas':{'type':'MossCanvas','w':doc.w,'h':doc.h,'rgba':list(b)}}}))
        sys.stdout.buffer.write(buf.getvalue());return 0
    except (ValueError,OSError,TypeError,KeyError,RecursionError) as e:p.exit(2,encode({'error':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
