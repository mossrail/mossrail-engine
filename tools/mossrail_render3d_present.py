"""Headless linear-light multi-view composition of actual RGBA16F readbacks."""
from array import array
from hashlib import sha256
from io import BytesIO
import math
import re
from struct import iter_unpack, unpack_from

from PIL import Image, PngImagePlugin
from mossrail_document import Fault

SCHEMA='mossrail.render3d.present/v1'
MAX_DIM=2048
MAX_PIXELS=1024*1024
ID=re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,47}\Z')

# D65 sRGB-linear -> XYZ -> Display-P3-linear; no chromatic adaptation.
# https://www.w3.org/TR/css-color-4/#color-conversion-code
_SRGB_XYZ=((506752/1228815,87881/245763,12673/70218),
           (87098/409605,175762/245763,12673/175545),
           (7918/409605,87881/737289,1001167/1053270))
_XYZ_P3=((446124/178915,-333277/357830,-72051/178915),
         (-14852/17905,63121/35810,423/17905),
         (11844/330415,-50337/660830,316169/330415))
_SRGB_P3=tuple(tuple(sum(b[k]*_SRGB_XYZ[k][j] for k in range(3)) for j in range(3)) for b in _XYZ_P3)



def need(ok,msg):
    if not ok:
        raise Fault('MR_RENDER3D_PRESENT',msg)


def number(v,lo,hi):
    return type(v) in (int,float) and lo<=v<=hi and math.isfinite(v)


def vector(v,n,lo,hi):
    return type(v) in (list,tuple) and len(v)==n and all(number(k,lo,hi) for k in v)


def dimensions(size):
    need(type(size) in (list,tuple) and len(size)==2 and all(type(v) is int and 1<=v<=MAX_DIM for v in size)
         and size[0]*size[1]<=MAX_PIXELS,'Image dimensions exceed the headless pixel budget.')
    return tuple(size)


def stereo(camera,eye,right,separation):
    """Derive two parallel views, preserving projection and translating world-space eye.

    Matrix uses OpenGL column-major clip-from-world convention. No toe-in,
    convergence plane, headset model, distortion or display transport.
    """
    need(vector(camera,16,-1e6,1e6) and vector(eye,3,-1e6,1e6)
         and vector(right,3,-1e6,1e6) and number(separation,1e-6,100),
         'Invalid stereo camera or baseline.')
    length=math.sqrt(sum(k*k for k in right))
    need(length>=1e-8,'Stereo requires a valid world-space camera-right axis.')
    answer={}
    for name,sign in (('left',-1),('right',1)):
        offset=[k/length*separation*.5*sign for k in right]
        matrix=list(camera)
        # clip' = M * T(-offset) * world.
        for row in range(4):
            matrix[12+row]-=sum(camera[4*axis+row]*offset[axis] for axis in range(3))
        answer[name]={'camera':matrix,'eye':[p+d for p,d in zip(eye,offset)]}
    return answer


def _rgba_frame(frame):
    need(type(frame) is dict and {'size','rows','rgba16f_le'}<=frame.keys()
         and frame['rows'] in ('top-down','bottom-up'),'Expected an oriented RGBA16F readback.')
    w,h=dimensions(frame['size'])
    raw=frame['rgba16f_le']
    need(type(raw) is bytes and len(raw)==8*w*h,'RGBA16F readback length differs from its dimensions.')
    return w,h,raw,frame['rows']


def encode_channel(value,tone,transfer,exposure):
    v=max(0.0,value*exposure)
    v=min(v,1.0) if tone=='clip' else v/(1+v)
    if transfer in ('srgb','display-p3'):
        v=12.92*v if v<=.0031308 else 1.055*v**(1/2.4)-.055
    return min(255,max(0,int(v*255+.5)))


def compose(frames,profile):
    """Nearest-placement ordered source-over on linear, straight-alpha inputs."""
    need(type(frames) is dict and 1<=len(frames)<=8 and all(type(k) is str and ID.fullmatch(k) for k in frames),
         'Expected 1–8 named rendered camera frames.')
    need(type(profile) is dict and set(profile)=={'size','layout','transfer','tone','exposure_ev','background'},
         'Invalid present compositor profile.')
    w,h=dimensions(profile['size'])
    transfer,tone,ev,background=(profile[k] for k in ('transfer','tone','exposure_ev','background'))
    need(transfer in ('linear','srgb','display-p3') and tone in ('clip','reinhard') and number(ev,-8,8)
         and vector(background,4,0,65504) and background[3]<=1,'Invalid color-management settings.')
    layout=profile['layout']
    need(type(layout) is list and 1<=len(layout)<=8,'Expected 1–8 ordered camera rectangles.')
    images={name:_rgba_frame(value) for name,value in frames.items()}
    need(sum(i[0]*i[1] for i in images.values())<=2*MAX_PIXELS,'Input camera pixels exceed the total budget.')
    placed=[]
    for item in layout:
        need(type(item) is dict and set(item)=={'camera','rect'} and type(item['camera']) is str
             and item['camera'] in images and type(item['rect']) in (list,tuple) and len(item['rect'])==4
             and all(type(v) is int for v in item['rect']),'Invalid camera placement.')
        x,y,ww,hh=item['rect']
        need(x>=0 and y>=0 and ww>=1 and hh>=1 and x+ww<=w and y+hh<=h,'Camera rectangle exits the canvas.')
        placed.append((item['camera'],x,y,ww,hh))
    need(sum(p[3]*p[4] for p in placed)<=4*MAX_PIXELS,'Compositor layer work exceeds the pixel budget.')
    for sw,sh,raw,rows in images.values():
        need(all(all(math.isfinite(v) for v in pixel) and 0<=pixel[3]<=1 for pixel in iter_unpack('<4e',raw)),
             'RGBA16F contains non-finite color or non-normalized alpha.')
    red,green,blue,a=background
    target=array('f',[red*a,green*a,blue*a,a])*(w*h)
    for name,x,y,ww,hh in placed:
        sw,sh,raw,rows=images[name]
        for dy in range(hh):
            sy=dy*sh//hh
            if rows=='bottom-up':
                sy=sh-1-sy
            for dx in range(ww):
                red,green,blue,alpha=unpack_from('<4e',raw,(sy*sw+dx*sw//ww)*8)
                if alpha==0:
                    continue
                i=((y+dy)*w+x+dx)*4
                remain=1-alpha
                target[i]=red*alpha+target[i]*remain
                target[i+1]=green*alpha+target[i+1]*remain
                target[i+2]=blue*alpha+target[i+2]*remain
                target[i+3]=alpha+target[i+3]*remain
    out=bytearray(4*w*h)
    exposure=2**ev
    for i in range(0,len(out),4):
        alpha=target[i+3]
        if alpha>0:
            straight=tuple(target[i+c]/alpha for c in range(3))
            if transfer=='display-p3':
                straight=tuple(sum(a*b for a,b in zip(row,straight)) for row in _SRGB_P3)
            for c,v in enumerate(straight):
                out[i+c]=encode_channel(v,tone,transfer,exposure)
            out[i+3]=min(255,int(alpha*255+.5))
    rgba8=bytes(out)
    encoding=PngImagePlugin.PngInfo()
    if transfer=='srgb':
        encoding.add(b'sRGB',b'\x00')
    elif transfer=='display-p3':
        # Explicit full-range Display-P3 under PNG 3: https://www.w3.org/TR/png-3/#cICP
        encoding.add(b'cICP',bytes((12,13,0,1)))
    else:
        encoding.add(b'gAMA',b'\x00\x01\x86\xa0') # PNG gamma 1.0
    png=BytesIO()
    Image.frombytes('RGBA',(w,h),rgba8).save(png,format='PNG',pnginfo=encoding)
    packed=png.getvalue()
    return {'png':packed,'rgba8':rgba8,'report':{
        'schema':SCHEMA,'size':[w,h],'rows':'top-down','output_format':'RGBA8',
        'input_color':'linear sRGB primaries','transfer':transfer,
        'output_color':'Display-P3' if transfer=='display-p3' else 'sRGB primaries','tone':tone,'exposure_ev':ev,
        'layout':[{'camera':name,'rect':[x,y,ww,hh]} for name,x,y,ww,hh in placed],
        'sources':{name:{'size':[sw,sh],'rows':rows,'rgba16f_sha256':sha256(raw).hexdigest()}
                   for name,(sw,sh,raw,rows) in images.items()},
        'rgba8_sha256':sha256(rgba8).hexdigest(),'png_sha256':sha256(packed).hexdigest(),
        'physical_display':False,'vr_runtime':False}}
