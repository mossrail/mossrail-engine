"""Project approved raster textures into a depth-resolved world AABB, headlessly."""
from hashlib import sha256
import math
import re
from struct import iter_unpack, pack_into

from mossrail_document import Fault
from mossrail_render3d_texture_stream import Page

SCHEMA='mossrail.render3d.decals/v1'
LIM=1024*1024
ID=re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,47}\Z')
AXES={'x':(1,2),'y':(0,2),'z':(0,1)}


def need(ok,msg):
    if not ok:
        raise Fault('MR_RENDER3D_DECAL',msg)


def number(v,lo,hi):
    return type(v) in (int,float) and lo<=v<=hi and math.isfinite(v)


def vector(v,n,lo,hi):
    return type(v) in (list,tuple) and len(v)==n and all(number(n,lo,hi) for n in v)


def inverse(camera):
    need(vector(camera,16,-1e6,1e6),'Invalid column-major clip-from-world matrix.')
    work=[[float(camera[4*i+r]) for i in range(4)]+[float(r==i) for i in range(4)] for r in range(4)]
    for col in range(4):
        row=max(range(col,4),key=lambda r:abs(work[r][col]))
        pivot=work[row][col]
        need(abs(pivot)>1e-12,'Cannot reconstruct depth from a singular camera.')
        work[col],work[row]=work[row],work[col]
        work[col]=[v/pivot for v in work[col]]
        for r in range(4):
            if r!=col:
                scale=work[r][col]
                work[r]=[v-scale*s for v,s in zip(work[r],work[col])]
    return [row[4:] for row in work]


def reconstruct(matrix,x,y,depth):
    q=(x,y,2*depth-1,1.0)
    world=[sum(a*b for a,b in zip(row,q)) for row in matrix]
    if abs(world[3])<=1e-12:
        return None
    divided=tuple(k/world[3] for k in world[:3])
    return divided if all(math.isfinite(k) for k in divided) else None


def srgb(v):
    unit=v/255
    return unit/12.92 if unit<=.04045 else ((unit+.055)/1.055)**2.4


S_TABLE=tuple(srgb(i) for i in range(256))


def _frame(frame):
    need(type(frame) is dict and {'size','rgba16f_le','depth'}<=frame.keys()
         and frame.get('rows','bottom-up')=='bottom-up','Expected bottom-up color and depth buffers.')
    size=frame['size']
    need(type(size) in (list,tuple) and len(size)==2 and all(type(v) is int and 1<=v<=2048 for v in size)
         and size[0]*size[1]<=LIM,'Invalid decal buffer dimensions.')
    n=size[0]*size[1]
    rgba,depth=frame['rgba16f_le'],frame['depth']
    need(type(rgba) is bytes and len(rgba)==n*8,'Unexpected RGBA16F byte count.')
    if type(depth) is bytes:
        need(len(depth)==n*4,'Unexpected f32 depth byte count.')
        depth=(d for d, in iter_unpack('<f',depth))
    else:
        need(type(depth) in (list,tuple) and len(depth)==n,'Unexpected depth sample count.')
    return *size,rgba,depth


def compose(frame,camera,decals):
    """Mask/project source-over only onto pixels inside each decal world volume."""
    w,h,raw,depth=_frame(frame)
    matrix=inverse(camera)
    need(type(decals) is list and len(decals)<=16 and w*h*len(decals)<=4*LIM,'Decal work exceeds its bounds.')
    names=set()
    checked=[]
    infos=[]
    for decal in decals:
        need(type(decal) is dict and set(decal)=={'id','lo','hi','axis','opacity','page'},'Invalid decal fields.')
        name,lo,hi,axis,opacity,page=(decal[k] for k in ('id','lo','hi','axis','opacity','page'))
        need(type(name) is str and ID.fullmatch(name) and name not in names and type(axis) is str and axis in AXES
             and vector(lo,3,-1e6,1e6) and vector(hi,3,-1e6,1e6) and all(b-a>=1e-9 for a,b in zip(lo,hi))
             and number(opacity,0,1) and isinstance(page,Page),'Invalid decal bounds, projection or page.')
        need(type(page.width) is int and type(page.height) is int and 1<=page.width<=1024 and 1<=page.height<=1024
             and type(page.rgba) is bytes and len(page.rgba)==page.width*page.height*4,
             'Invalid immutable sRGB texture page.')
        names.add(name)
        checked.append((lo,hi,AXES[axis],opacity,page))
        infos.append({'id':name,'world_aabb':[list(lo),list(hi)],'axis':axis,'pixels':0,
                      'page_rgba_sha256':sha256(page.rgba).hexdigest()})
    result=bytearray(raw)
    changed=masked=0
    for i,(pixel,d) in enumerate(zip(iter_unpack('<4e',raw),depth)):
        need(number(d,0,1) and all(math.isfinite(k) for k in pixel) and 0<=pixel[3]<=1,
             'Invalid finite color, alpha or normalized depth sample.')
        if d>=1 or pixel[3]==0:
            masked+=1
            continue
        if not checked:
            continue
        world=reconstruct(matrix,2*((i%w)+.5)/w-1,2*((i//w)+.5)/h-1,d)
        if world is None:
            continue
        red,green,blue,alpha=pixel
        hit=False
        for j,(lo,hi,(a,b),opacity,page) in enumerate(checked):
            if not opacity or not all(lo[k]<=world[k]<=hi[k] for k in range(3)):
                continue
            u=(world[a]-lo[a])/(hi[a]-lo[a])
            v=(world[b]-lo[b])/(hi[b]-lo[b])
            tx=min(page.width-1,int(u*page.width))
            ty=min(page.height-1,int((1-v)*page.height))
            r,g,bl,mask=page.texel(tx,ty)
            src=opacity*mask/255
            if not src:
                continue
            remain=alpha*(1-src)
            combined=src+remain
            red,green,blue=((S_TABLE[k]*src+x*remain)/combined
                           for k,x in ((r,red),(g,green),(bl,blue)))
            alpha=combined
            infos[j]['pixels']+=1
            hit=True
        if hit:
            pack_into('<4e',result,i*8,red,green,blue,alpha)
            changed+=1
    out=bytes(result)
    return {'frame':{**frame,'rgba16f_le':out},'report':{
        'schema':SCHEMA,'depth_convention':'OpenGL [0,1], bottom-up','size':[w,h],
        'coverage_pixels':changed,'depth_or_alpha_masked_pixels':masked,'decals':infos,
        'rgba16f_input_sha256':sha256(raw).hexdigest(),'rgba16f_output_sha256':sha256(out).hexdigest()}}
