"""Byte-space local lighting, projected blockers and screen-aligned normals."""
from math import sqrt
from PIL import Image
from mossrail_document import Fault

def need(ok, msg):
    if not ok:
        raise Fault('MR_RENDER2D_LIGHT', msg)

def whole(x, low, high):
    return type(x) is int and low <= x <= high

def color(x):
    return type(x) is list and len(x) == 3 and all(whole(v,0,255) for v in x)

def intersects(px,py,lx,ly,box):
    enter, leave = 0., 1.
    for start,delta,lo,hi in ((lx,px-lx,box[0],box[2]),(ly,py-ly,box[1],box[3])):
        if not delta:
            if not lo <= start <= hi:
                return False
            continue
        a,b = sorted(((lo-start)/delta,(hi-start)/delta))
        enter, leave = max(enter,a),min(leave,b)
        if enter > leave:
            return False
    return True

def lighting(im,spec,normals=None):
    w,h = im.size
    need(im.mode=='RGBA' and 1<=w<=2048 and 1<=h<=2048 and w*h<=1024**2, 'Lighting target exceeds pixel/mode bounds.')
    need(normals is None or normals.mode=='RGBA' and normals.size==im.size, 'Expected same-size RGBA normals.')
    need(type(spec) is dict and spec.keys()=={'ambient','lights','blockers'} and color(spec['ambient'])
         and type(spec['lights']) is list and len(spec['lights'])<=16
         and type(spec['blockers']) is list and len(spec['blockers'])<=32, 'Invalid lighting specification.')
    boxes=[]
    for b in spec['blockers']:
        need(type(b) is dict and b.keys()=={'x','y','w','h'} and all(whole(b[k],-2048,4096) for k in ('x','y'))
             and all(whole(b[k],1,2048) for k in ('w','h')), 'Invalid projected blocker.')
        boxes.append((b['x'],b['y'],b['x']+b['w'],b['y']+b['h']))
    jobs=[]
    work=w*h
    for l in spec['lights']:
        need(type(l) is dict and l.keys()=={'x','y','radius','height','color','intensity'}
             and all(whole(l[k],-2048,4096) for k in ('x','y')) and all(whole(l[k],1,2048) for k in ('radius','height'))
             and color(l['color']) and whole(l['intensity'],0,1000), 'Invalid local point light.')
        x,y,r = (l[k] for k in ('x','y','radius'))
        x0,y0,x1,y1 = max(0,x-r),max(0,y-r),min(w,x+r),min(h,y+r)
        work += max(0,x1-x0)*max(0,y1-y0)*(1+len(boxes))
        need(work<=12_000_000, 'Light and shadow work budget exceeded.')
        jobs.append((l,x0,y0,x1,y1))
    raw = bytearray(im.tobytes())
    nm = None if normals is None else normals.tobytes()
    factors = bytearray(bytes(spec['ambient'])*(w*h))
    for l,x0,y0,x1,y1 in jobs:
        lx,ly,r,z,power = (l[k] for k in ('x','y','radius','height','intensity'))
        if not power:
            continue
        for y in range(y0,y1):
            for x in range(x0,x1):
                i=y*w+x; j=i*4; px,py=x+.5,y+.5
                dx,dy=lx-px,ly-py
                d2=dx*dx+dy*dy
                if not raw[j+3] or d2>=r*r or any(intersects(px,py,lx,ly,b) for b in boxes):
                    continue
                inv=1/sqrt(d2+z*z)
                cosine=z*inv
                if nm is not None and nm[j+3]:
                    nx,ny,nz=(nm[j+c]*2-255 for c in range(3))
                    length=nx*nx+ny*ny+nz*nz
                    if length>3:
                        cosine=max(0.,(nx*dx+ny*dy+nz*z)*inv/sqrt(length))
                gain=(1-sqrt(d2)/r)*cosine*power/1000
                for c in range(3):
                    k=i*3+c
                    factors[k]=min(255,factors[k]+int(l['color'][c]*gain+.5))
    for i in range(w*h):
        j=i*4
        if raw[j+3]:
            for c in range(3):
                raw[j+c]=(raw[j+c]*factors[i*3+c]+127)//255
    return Image.frombytes('RGBA', im.size, bytes(raw))
