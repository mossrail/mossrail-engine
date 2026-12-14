"""Multiple simultaneous logical display targets plus optional local read-only XRandR preflight."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
from threading import Lock

from mossrail_document import Fault
from mossrail_render3d_present import compose,dimensions

SCHEMA='mossrail.render3d.displays/v1'
DEST=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z')
LOCAL=re.compile(r':[0-9]{1,5}(?:\.[0-9]{1,3})?\Z')
HEADER=re.compile(r'Monitors:\s+([0-9]{1,2})\Z')
MONITOR=re.compile(r'\s*([0-9]{1,2}):\s+(\+?\*?)([A-Za-z0-9][A-Za-z0-9_.-]{0,63})'
                   r'\s+([0-9]{1,6})/[0-9]{1,6}x([0-9]{1,6})/[0-9]{1,6}'
                   r'([+-][0-9]{1,7})([+-][0-9]{1,7})(?:\s+.*)?\Z')
MAX_OUTPUT=16384
MAX_TOTAL=2*1024*1024


def need(ok,msg):
    if not ok:
        raise Fault('MR_RENDER3D_DISPLAYS',msg)


def parse_monitors(raw):
    """Interpret real XRandR monitor names/geometries, not physical device identities."""
    need(type(raw) is bytes and 0<len(raw)<=MAX_OUTPUT,'Invalid XRandR receipt length.')
    try:
        lines=raw.decode('utf-8').splitlines()
    except UnicodeError as exc:
        raise Fault('MR_RENDER3D_DISPLAYS','Invalid XRandR receipt encoding.') from exc
    header=HEADER.fullmatch(lines[0]) if lines else None
    need(header is not None and 0<=int(header[1])<=16 and len(lines)==int(header[1])+1,
         'Unsupported XRandR monitor report.')
    out=[]
    seen=set()
    for i,line in enumerate(lines[1:]):
        row=MONITOR.fullmatch(line)
        need(row is not None and int(row[1])==i and row[3] not in seen and int(row[4])>0 and int(row[5])>0,
             'Unsupported or duplicate XRandR monitor entry.')
        seen.add(row[3])
        out.append({'id':row[3],'geometry':[int(row[6]),int(row[7]),int(row[4]),int(row[5])],
                    'primary':'*' in row[2]})
    return out


def preflight():
    """Query names only on an already configured local X display. No presentation."""
    initialized={'provider':'xrandr','status':'unavailable','monitors':[]}
    display=os.environ.get('DISPLAY','')
    if not LOCAL.fullmatch(display):
        return {**initialized,'reason':'no_local_x_display'}
    bin=Path('/usr/bin/xrandr')
    if not bin.is_file():
        return {**initialized,'reason':'xrandr_unavailable'}
    env={'PATH':os.defpath,'DISPLAY':display,'LC_ALL':'C'}
    for field in ('XAUTHORITY','HOME'):
        v=os.environ.get(field)
        if v and len(v)<=4096:
            env[field]=v # Xlib may resolve the existing local session handshake; never report it.
    try:
        with tempfile.TemporaryFile() as stdout:
            r=subprocess.run(['/usr/bin/prlimit','--fsize='+str(MAX_OUTPUT),'--',str(bin),'--listmonitors'],
                             env=env,stdin=subprocess.DEVNULL,stdout=stdout,stderr=subprocess.DEVNULL,
                             timeout=3,check=False)
            if r.returncode:
                return {**initialized,'reason':'xrandr_query_failed'}
            stdout.seek(0)
            monitors=parse_monitors(stdout.read(MAX_OUTPUT+1))
    except (OSError,subprocess.TimeoutExpired,Fault):
        return {**initialized,'reason':'xrandr_query_failed'}
    return {**initialized,'status':'available','monitors':monitors}


def route(frames,targets,*,desktop=False):
    """Produce every logical target in one all-or-fail, in-memory headless request."""
    need(type(targets) is list and 1<=len(targets)<=4 and type(desktop) is bool,
         'Expected one to four logical displays.')
    declared=[]
    names=set()
    monitors=set()
    size_total=0
    for target in targets:
        need(type(target) is dict and {'id','profile'}<=target.keys()<={'id','profile','monitor'},
             'Invalid logical display descriptor.')
        name,profile,monitor=target['id'],target['profile'],target.get('monitor')
        need(type(name) is str and DEST.fullmatch(name) and name not in names and type(profile) is dict
             and (monitor is None or type(monitor) is str and DEST.fullmatch(monitor) and monitor not in monitors),
             'Invalid or duplicate display/monitor ID.')
        w,h=dimensions(profile.get('size'))
        size_total+=w*h
        need(size_total<=MAX_TOTAL,'Logical display requests exceed aggregate canvas budget.')
        names.add(name)
        if monitor is not None:
            monitors.add(monitor)
        declared.append((name,profile,monitor))
    prepared={name:compose(frames,profile) for name,profile,_monitor in declared}
    observed=preflight() if desktop else {'provider':None,'status':'not_requested','monitors':[]}
    known={row['id'] for row in observed['monitors']}
    summary=[]
    for name,profile,monitor in declared:
        binding=('not_requested' if monitor is None or not desktop else
                 'unavailable' if observed['status']!='available' else 'matched' if monitor in known else 'not_found')
        present=prepared[name]['report']
        summary.append({'id':name,'monitor_id':monitor,'preflight':binding,'size':present['size'],
                        'cameras':[placement['camera'] for placement in present['layout']],
                        'rgba8_sha256':present['rgba8_sha256'],'png_sha256':present['png_sha256']})
    return {'targets':prepared,'report':{'schema':SCHEMA,'targets':summary,'platform_preflight':observed,
            'headless':True,'desktop_presented':False,'physical_display_verified':False}}


def _SDL():
    import ctypes as c
    try:
        dll=c.CDLL('libSDL2-2.0.so.0')
        ptr,num,u,strp=c.c_void_p,c.c_int,c.c_uint32,c.c_char_p
        specs={
            'SDL_WasInit':(u,u),'SDL_InitSubSystem':(num,u),'SDL_QuitSubSystem':(None,u),
            'SDL_SetHintWithPriority':(num,strp,strp,num),'SDL_ResetHint':(num,strp),'SDL_GetHint':(strp,strp),
            'SDL_GetCurrentVideoDriver':(strp,), 'SDL_GetNumVideoDisplays':(num,),
            'SDL_CreateWindow':(ptr,strp,num,num,num,num,u),'SDL_DestroyWindow':(None,ptr),
            'SDL_GetWindowDisplayIndex':(num,ptr),'SDL_CreateRenderer':(ptr,ptr,num,u),
            'SDL_DestroyRenderer':(None,ptr),'SDL_GetRendererOutputSize':(num,ptr,c.POINTER(num),c.POINTER(num)),
            'SDL_CreateTexture':(ptr,ptr,u,num,num,num),'SDL_DestroyTexture':(None,ptr),
            'SDL_SetTextureBlendMode':(num,ptr,num),
            'SDL_UpdateTexture':(num,ptr,ptr,ptr,num),'SDL_RenderCopy':(num,ptr,ptr,ptr,ptr),
            'SDL_RenderReadPixels':(num,ptr,ptr,u,ptr,num),'SDL_RenderPresent':(None,ptr),
            'SDL_PumpEvents':(None,),
        }
        api={}
        for name,(out,*args) in specs.items():
            sym=getattr(dll,name)
            sym.restype,sym.argtypes=out,args
            api[name[4:]]=sym
        return c,api
    except (AttributeError,OSError) as exc:
        raise Fault('MR_RENDER3D_DISPLAYS','Supported SDL2 runtime is unavailable.') from exc


def _opaque_rgba(rgba):
    """An opaque raster for SDL surfaces, irrespective of platform alpha handling."""
    flat=bytearray(rgba)
    for i in range(0,len(flat),4):
        a=flat[i+3]
        if a!=255:
            for k in range(3):
                flat[i+k]=(flat[i+k]*a+127)//255
            flat[i+3]=255
    return bytes(flat)


_SDL_LOCK=Lock()


def show_sdl(targets_result,display_indices,seconds,*,test_dummy=False):
    """Explicit SDL software window path; never silently falls back to dummy video."""
    from hashlib import sha256
    import math
    import sys
    from time import monotonic,sleep
    need(type(targets_result) is dict and type(targets_result.get('targets')) is dict
         and 1<=len(targets_result['targets'])<=4 and type(display_indices) is dict
         and display_indices.keys()==targets_result['targets'].keys()
         and all(type(index) is int and 0<=index<=15 for index in display_indices.values()),
         'Specify an SDL display index for every requested target.')
    need(type(test_dummy) is bool and type(seconds) in (int,float) and 0<=seconds<=15
         and math.isfinite(seconds) and (test_dummy or seconds>0),'Invalid bounded window session duration.')
    views={}
    total=0
    for name,item in targets_result['targets'].items():
        need(type(name) is str and DEST.fullmatch(name) and type(item) is dict
             and type(item.get('report')) is dict,'Invalid composed display target.')
        need(item['report'].get('transfer')=='srgb',
             'SDL window output expects encoded sRGB; use PNG for alternate color spaces.')
        w,h=dimensions(item['report'].get('size'))
        raw=item.get('rgba8')
        total+=w*h
        need(type(raw) is bytes and len(raw)==4*w*h and total<=MAX_TOTAL,'Invalid SDL target pixels.')
        views[name]=(w,h,_opaque_rgba(raw))

    display=os.environ.get('DISPLAY','')
    need(test_dummy or not display or LOCAL.fullmatch(display),
         'Remote X display addresses are outside this local presentation path.')
    with _SDL_LOCK:
        c,s=_SDL()
        video=0x20
        hint=b'SDL_VIDEODRIVER'
        # SDL_PIXELFORMAT_RGBA32 is a native-endian alias for RGBA byte order.
        fmt=0x16762004 if sys.byteorder=='little' else 0x16462004
        need(not s['WasInit'](video),'SDL video is already owned by another local component.')
        old=None
        set_hint=False
        initialized=False
        cleanup=[]
        observed=[]
        try:
            if test_dummy:
                old=s['GetHint'](hint)
                need(s['SetHintWithPriority'](hint,b'dummy',2)==1,'SDL dummy test driver could not be selected.')
                set_hint=True
            need(s['InitSubSystem'](video)==0,'SDL could not initialize the requested video path.')
            initialized=True
            driver=s['GetCurrentVideoDriver']()
            need(driver==b'dummy' if test_dummy else driver in (b'x11',b'wayland',b'windows',b'cocoa'),
                 'No supported native desktop SDL driver was selected.')
            count=s['GetNumVideoDisplays']()
            need(count>0 and all(v<count for v in display_indices.values()),'Requested SDL display index is unavailable.')
            for name,(w,h,rgba) in views.items():
                index=display_indices[name]
                centered=0x2FFF0000|index
                window=s['CreateWindow'](name.encode('ascii'),centered,centered,w,h,4)
                need(window,'Could not create a verified SDL display window.')
                cleanup.append(('DestroyWindow',window))
                actual=s['GetWindowDisplayIndex'](window)
                need(actual==index,'SDL placed the window on a different display.')
                renderer=s['CreateRenderer'](window,-1,1) # SDL_RENDERER_SOFTWARE
                need(renderer,'SDL software renderer unavailable.')
                cleanup.append(('DestroyRenderer',renderer))
                ow,oh=c.c_int(),c.c_int()
                need(s['GetRendererOutputSize'](renderer,c.byref(ow),c.byref(oh))==0 and (ow.value,oh.value)==(w,h),
                     'SDL software drawable dimensions do not match the composed raster.')
                texture=s['CreateTexture'](renderer,fmt,1,w,h) # streaming
                need(texture,'SDL could not allocate a software RGBA texture.')
                cleanup.append(('DestroyTexture',texture))
                src=c.create_string_buffer(rgba)
                dst=c.create_string_buffer(len(rgba))
                need(s['SetTextureBlendMode'](texture,0)==0 and
                     s['UpdateTexture'](texture,None,c.cast(src,c.c_void_p),w*4)==0 and
                     s['RenderCopy'](renderer,texture,None,None)==0 and
                     s['RenderReadPixels'](renderer,None,fmt,c.cast(dst,c.c_void_p),w*4)==0,
                     'SDL could not upload, render and read back the display target.')
                read=dst.raw
                need(read==rgba,'SDL software drawable readback differs from the uploaded target.')
                s['RenderPresent'](renderer)
                observed.append({'target':name,'requested_display':index,'window_display':actual,
                                 'size':[w,h],'verified_rgba8_sha256':sha256(read).hexdigest()})
            end=monotonic()+seconds
            while monotonic()<end:
                s['PumpEvents']()
                sleep(max(0,min(.01,end-monotonic())))
            return {'schema':'mossrail.render3d.sdl-display/v1','driver':driver.decode('ascii'),
                    'display_count':count,'windows':observed,'software':True,'test_dummy':test_dummy,
                    'physical_display_verified':False,'alpha_policy':'encoded-rgba8-over-black'}
        finally:
            for destroy,handle in reversed(cleanup):
                s[destroy](handle)
            if initialized:
                s['QuitSubSystem'](video)
            if set_hint:
                s['ResetHint'](hint)
                if old is not None:
                    s['SetHintWithPriority'](hint,old,2)
