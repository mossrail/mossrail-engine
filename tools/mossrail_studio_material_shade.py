"""Bounded CPU material preview: GGX reference and stylized shading."""
import math

from PIL import Image


def srgb_to_linear(x):
    """IEC sRGB electro-optical transfer on normalized [0,1] input."""
    return x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4


def linear_to_srgb(x):
    """IEC sRGB inverse transfer on normalized [0,1] input."""
    return x*12.92 if x<=.0031308 else 1.055*x**(1/2.4)-.055


LUT=tuple(srgb_to_linear(n/255) for n in range(256))


def _need(ok,message):
    if not ok:
        raise ValueError(message)


def _number(x,lo,hi):
    return type(x) in (int,float) and lo<=x<=hi


def _vec(v,n,lo,hi):
    return type(v) in (tuple,list) and len(v)==n and all(_number(x,lo,hi) for x in v)


def _dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def _unit(v):
    n=math.hypot(*v)
    return tuple(x/n for x in v) if n>1e-8 else None


def _cross(a,b):
    x,y,z=a; u,v,w=b
    return y*w-z*v,z*u-x*w,x*v-y*u


def _shade(base,n,l,half,rough,metal,ao,mode,color,radiance,exposure):
    nv=max(0,n[2]); nl=max(0,_dot(n,l))
    nh=max(0,_dot(n,half)); vh=max(0,half[2])
    # Trowbridge-Reitz GGX D, exact height-correlated Smith visibility, Schlick F.
    alpha=max(.045,rough)**2; a2=alpha**2
    d=a2/(math.pi*(nh*nh*(a2-1)+1)**2)
    vis=.5/max(1e-8,nl*math.sqrt(nv*nv*(1-a2)+a2)+nv*math.sqrt(nl*nl*(1-a2)+a2))
    fresnel_grazing=(1-vh)**5
    rgb=[]
    for surface,light in zip(base,color):
        f0=.04*(1-metal)+surface*metal
        f=f0+(1-f0)*fresnel_grazing
        ambient=surface*ao*.13*(1-.5*metal)
        if mode=='pbr':
            direct=(surface*(1-f)*(1-metal)/math.pi+d*vis*f)*nl if nv>0 else 0
        else:
            band=0 if nl<=.08 else .22 if nl<.40 else .58 if nl<.72 else 1.
            highlight=f*.35 if nv>0 and nl>0 and nh>.97-.25*rough else 0
            direct=surface*(1-.6*metal)*band*.7+highlight
        linear=(ambient+direct*light*radiance)*exposure
        rgb.append(round(255*min(1,max(0,linear_to_srgb(linear/(1+linear))))))
    return rgb


def render(albedo,normal,roughness,metallic,ao,profile):
    """Render an orthographic UV sphere from provided texture pixels, no I/O."""
    _need(type(profile) is dict and profile.keys()=={'size','mode','light_dir','light_color','radiance','exposure','repeat'},
          'Expected exact material preview fields.')
    size,mode,direction,color,radiance,exposure,repeat=(profile[k] for k in
        ('size','mode','light_dir','light_color','radiance','exposure','repeat'))
    _need(type(size) in (list,tuple) and len(size)==2 and all(type(x) is int and 8<=x<=512 for x in size)
          and mode in ('pbr','toon') and _vec(direction,3,-1,1) and _vec(color,3,0,1)
          and _number(radiance,0,32) and _number(exposure,.01,16) and _vec(repeat,2,.125,32),
          'Invalid viewport, light, exposure or UV repeat scale.')
    light=_unit(direction)
    _need(light is not None,'Light direction cannot be zero.')
    textures=(albedo,normal,roughness,metallic,ao)
    _need(all(isinstance(im,Image.Image) and im.mode in modes for im,modes in zip(
          textures,(('RGB','RGBA'),('RGB',),('L',),('L',),('L',)))), 'Expected RGB(A), RGB, L, L, L material textures.')
    tw,th=albedo.size
    _need(1<=tw<=4096 and 1<=th<=4096 and tw*th<=4*1024*1024 and all(im.size==(tw,th) for im in textures),
          'Material texture dimensions must agree and fit the texel budget.')
    ai,ni,ri,mi,oi=map(Image.Image.load,textures)
    half=_unit((light[0],light[1],light[2]+1)) or (0,0,0)
    w,h=size
    output=bytearray(bytes((24,25,27))*w*h)
    radius=min(w,h)*.46
    for y in range(h):
        sy=(h*.5-y-.5)/radius
        for x in range(w):
            sx=(x+.5-w*.5)/radius
            rho2=sx*sx+sy*sy
            if rho2>1:
                continue
            sz=math.sqrt(max(0,1-rho2)); n=(sx,sy,sz)
            u=.5+math.atan2(sx,sz)/(2*math.pi)
            v=math.acos(sy)/math.pi
            tex=(int((u*repeat[0]%1)*tw)%tw,int((v*repeat[1]%1)*th)%th)
            base=tuple(LUT[c] for c in ai[tex][:3])
            t=_unit((sz,0,-sx)) or (1,0,0)
            b=_cross(t,n)  # Tangent V points down the equirectangular map.
            tx,ty,tz=(c*2/255-1 for c in ni[tex])
            normal_world=_unit(tuple(a*tx+c*ty+d*tz for a,c,d in zip(t,b,n))) or n
            rgb=_shade(base,normal_world,light,half,ri[tex]/255,mi[tex]/255,oi[tex]/255,
                       mode,color,radiance,exposure)
            i=(y*w+x)*3; output[i:i+3]=bytes(rgb)
    return Image.frombytes('RGB',(w,h),bytes(output))
