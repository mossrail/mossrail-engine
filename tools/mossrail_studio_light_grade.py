"""Linear HDR pass crossfade, tint, and exposure/contrast grading."""
import math
import struct

PIXEL=struct.Struct('<4e')
HALF_MAX=65504.
LUMA=(.2126,.7152,.0722)


def _need(ok,msg):
    if not ok:
        raise ValueError(msg)


def _num(x,lo,hi):
    return type(x) in (int,float) and lo<=x<=hi


def _clip(x,low,high):
    return max(low,min(high,x))


def _srgb(x):
    return x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4


def kelvin_rgb(kelvin):
    """Approximate display-encoded blackbody swatch, linearized and max-normalized."""
    _need(_num(kelvin,1000,40000),'Kelvin must be between 1000 and 40000.')
    t=kelvin/100
    if t<=66:
        r=255.; g=99.4708025861*math.log(t)-161.1195681661
        b=0. if t<=19 else 138.5177312231*math.log(t-10)-305.0447927307
    else:
        r=329.698727446*(t-60)**-.1332047592
        g=288.1221695283*(t-60)**-.0755148492; b=255.
    linear=[_srgb(_clip(v/255,0,1)) for v in (r,g,b)]
    return [v/max(linear) for v in linear]


def _frame(frame):
    _need(type(frame) is dict and {'size','rows','rgba16f_le'}<=frame.keys(),
          'Expected an HDR RGBA16F frame.')
    size,order,raw=(frame[k] for k in ('size','rows','rgba16f_le'))
    _need(type(size) in (list,tuple) and len(size)==2 and all(type(n) is int and 1<=n<=8192 for n in size)
          and size[0]*size[1]<=2*1024*1024 and order in ('top-down','bottom-up')
          and type(raw) is bytes and len(raw)==size[0]*size[1]*PIXEL.size,
          'Invalid native dimensions, rows or RGBA16F buffer.')
    return tuple(size),order,raw


def grade(primary,secondary,profile):
    """Grade opaque mixed radiance in source row order, preserving alpha exactly."""
    size,rows,a=_frame(primary)
    second_size,second_rows,b=_frame(secondary)
    _need(size==second_size and rows==second_rows,'Native pass layouts differ.')
    _need(type(profile) is dict and profile.keys()=={'blend','kelvin','exposure_stops','contrast','luminance_midpoint'},
          'Expected exact grade profile.')
    weight,kelvin,stops,contrast,mid=(profile[k] for k in
        ('blend','kelvin','exposure_stops','contrast','luminance_midpoint'))
    _need(_num(weight,0,1) and _num(stops,-8,8) and _num(contrast,0,4) and _num(mid,1e-6,16),
          'Grade weights outside supported bounds.')
    tint=kelvin_rgb(kelvin)
    gain=2**stops
    out=bytearray(len(a)); opaque=high=low=0; peak=0.; total_luma=0.
    for i,(left,right) in enumerate(zip(PIXEL.iter_unpack(a),PIXEL.iter_unpack(b))):
        _need(left[3] in (0,1) and left[3]==right[3] and all(math.isfinite(x) for x in (*left[:3],*right[:3])),
              'HDR coverage differs or contains non-finite RGB.')
        at=i*PIXEL.size
        if not left[3]:
            # Transparent clear samples are ungraded, preserving hidden channels exactly.
            out[at:at+PIXEL.size]=a[at:at+PIXEL.size]
            continue
        opaque+=1
        mixed=[]
        for l,r,t in zip(left[:3],right[:3],tint):
            v=l+(r-l)*weight
            low+=v<0
            mixed.append(max(0.,v)*t)
        luminance=sum(c*k for c,k in zip(mixed,LUMA))
        target=max(0.,mid+(luminance-mid)*contrast)
        mapped=[c*(target/luminance)*gain for c in mixed] if luminance>0 else [target*gain]*3
        high+=sum(v>HALF_MAX for v in mapped)
        clamped=[min(HALF_MAX,v) for v in mapped]
        PIXEL.pack_into(out,at,*clamped,left[3])
        stored=PIXEL.unpack_from(out,at)
        peak=max(peak,*stored[:3])
        total_luma+=sum(x*y for x,y in zip(stored,LUMA))
    return {'size':list(size),'rows':rows,'rgba16f_le':bytes(out),
            'receipt':{'schema':'mossrail.studio-light-grade/v1','opaque_pixels':opaque,
                       'transparent_pixels':size[0]*size[1]-opaque,'coverage_preserved':True,
                       'kelvin_linear_rgb':tint,'exposure_gain':gain,
                       'clamped_high_channels':high,'clamped_negative_input_channels':low,
                       'max_opaque_channel':peak,'mean_opaque_luminance':total_luma/opaque if opaque else None,
                       'temperature_model':'approximate-blackbody-display-swatch-not-spectrum'}}
