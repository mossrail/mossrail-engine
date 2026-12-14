"""Direct native scene lighting across cameras, hours and atmospheric presets."""
import argparse
import io
import math
import os
import struct
import zipfile
from pathlib import Path
from PIL import Image

from mossrail_document import Workspace,Fault,decode,encode,sha
from mossrail_studio_art_bible import keys,require,slug
from mossrail_studio_geometry import blockout
from mossrail_studio_light_grade import grade,kelvin_rgb
from mossrail_studio_light_review import review,compare
from mossrail_render3d_visibility import render_frame
from mossrail_render3d_volume import compose as volume
from mossrail_render3d_present import compose as display

ROOT=Path(__file__).resolve().parents[1]


def numeric(x,a,b):
    return type(x) in (float,int) and a<=x<=b


def vec(v,n=3):
    return type(v) is list and len(v)==n and all(numeric(c,-100,100) for c in v)


def dot(x,y):
    return sum(a*b for a,b in zip(x,y))


def unit(v):
    h=math.hypot(*v)
    require(h>1e-8,'Invalid parallel or zero camera direction.')
    return [c/h for c in v]


def cross(x,y):
    return [x[1]*y[2]-x[2]*y[1],x[2]*y[0]-x[0]*y[2],x[0]*y[1]-x[1]*y[0]]


def camera(eye,target,fov,size):
    require(vec(eye) and vec(target) and numeric(fov,22,80),'Invalid camera.')
    f=unit([a-b for a,b in zip(target,eye)]); r=unit(cross(f,[0,1,0])); u=cross(r,f)
    g=[-x for x in f]
    view=[r+[-dot(r,eye)],u+[-dot(u,eye)],g+[-dot(g,eye)],[0,0,0,1]]
    z=1/math.tan(math.radians(fov)/2)
    ratio=size[0]/size[1]; near=.2;far=45
    proj=[[z/ratio,0,0,0],[0,z,0,0],[0,0,-(far+near)/(far-near),-2*far*near/(far-near)],[0,0,-1,0]]
    return [sum(proj[i][k]*view[k][j] for k in range(4)) for j in range(4) for i in range(4)]


def project(matrix,position,size,radius):
    x,y,z,h=(sum(matrix[j*4+i]*q for j,q in enumerate([*position,1])) for i in range(4))
    require(h>0,'Authored focal point is behind the camera.')
    x=round((.5+x/h/2)*size[0]);y=round((.5-y/h/2)*size[1])
    roi=[max(0,x-radius),max(0,y-radius),min(size[0],x+radius+1),min(size[1],y+radius+1)]
    require(roi[2]>roi[0] and roi[3]>roi[1],'Focal point is out of composition.')
    return roi


def material(r,settings):
    require(keys(settings,('kelvin','direction','strength')) and vec(settings['direction'])
            and numeric(settings['strength'],0,12),'Invalid light.')
    return {'base':r['base'],'emissive':[0,0,0],'light_dir':settings['direction'],
            'radiance':[x*settings['strength'] for x in kelvin_rgb(settings['kelvin'])],
            'metalness':r['metalness'],'roughness':r['roughness']}


def shoot(w,d):
    os.environ.setdefault("MESA_SHADER_CACHE_DISABLE","true")
    require(keys(d,('geometry','size','instances','material','focal_point','weather','cameras','shots'))
            and type(d['size']) is list and len(d['size'])==2 and all(type(v) is int and 48<=v<=160 for v in d['size'])
            and vec(d['focal_point']),'Unexpected direction-of-light job.')
    source=decode(w.read(d['geometry'],128*1024)[0])
    mesh,_=blockout(source['blockout'])
    vertices=[mesh['positions'][i] for t in mesh['triangles'] for i in t]
    r=max(math.hypot(*v) for v in vertices)
    require(type(d['instances']) is list and 2<=len(d['instances'])<=12 and all(vec(x) for x in d['instances']),
            'Depth separation requires a bounded scene with two or more instances.')
    instances=[[*a,r+1.e-4] for a in d['instances']]
    size=d['size']
    require(type(d['shots']) is list and 3<=len(d['shots'])<=12 and type(d['weather']) is dict and type(d['cameras']) is dict,
            'Invalid shot plan.')
    results={};images={}; render_report=None
    for shot in d['shots']:
        require(keys(shot,('id','camera','weather')) and slug(shot['id']) and shot['id'] not in results
                and shot['camera'] in d['cameras'] and shot['weather'] in d['weather'],'Invalid lighting shot.')
        c,p=d['cameras'][shot['camera']],d['weather'][shot['weather']]
        require(keys(c,('eye','target','fov')) and keys(p,('key','fill','grade','volume','background','clock')),
                'Missing camera, hour or weather parameters.')
        matrix=camera(c['eye'],c['target'],c['fov'],size)
        a=render_frame(vertices,instances,matrix,c['eye'],40,size,material(d['material'],p['key']),mode='deferred',read_depth=True)
        b=render_frame(vertices,instances,matrix,c['eye'],40,size,material(d['material'],p['fill']),mode='deferred')
        require(a['object_ids_le']==b['object_ids_le'],'Key/fill registered different pixels.')
        graded=grade(a,b,p['grade'])
        raw_frame={**a,'rgba16f_le':graded['rgba16f_le']}
        out,atmos=volume(raw_frame,matrix,p['volume'])
        preview=display({'main':out},{'size':size,'layout':[{'camera':'main','rect':[0,0,*size]}],
                        'transfer':'srgb','tone':'reinhard','exposure_ev':0,'background':p['background']})
        png=preview['png'];im=Image.open(io.BytesIO(png)).convert('RGB')
        width,height=size
        ids=[v[0] for v in struct.iter_unpack('<I',a['object_ids_le'])]
        mask=Image.frombytes('L',tuple(size),bytes(255 if x==1 else 0 for x in ids)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        depths=[a['depth'][y*width+x] if ids[y*width+x] else None
                for y in range(height-1,-1,-1) for x in range(width)]
        roi=project(matrix,d['focal_point'],size,12)
        stats=review(im,mask,roi=roi,anchor=roi,depth=depths)
        results[shot['id']]={'id':shot['id'],'clock':p['clock'],'camera_name':shot['camera'],'weather':shot['weather'],
                            'matrix':matrix,'weather_inputs':p,'grade':graded['receipt'],'atmosphere':atmos,
                            'focal_roi':roi,'review':stats,'png_sha256':sha(png),
                            'visible_instance_count':len(a['visible']),'depth_sha256':sha(encode(depths))}
        images[shot['id']+'.png']=png
        render_report=a['backend']
    sequence=list(results.values());continuity=[]
    for left,right in zip(sequence,sequence[1:]):
        same_preset=left['weather']==right['weather']
        la,ra=left['review']['anchor'],right['review']['anchor']
        if la['rect_xyxy']==ra['rect_xyxy']:
            rr=compare(left['review'],right['review'])
        else:
            rr={'anchor_delta_after_minus_before':{k:ra['luma'][k]-la['luma'][k] for k in ('p10','p50','p90')},
                'anchor_mean_delta_after_minus_before':ra['mean_luma']-la['mean_luma'],
                'anchor_views':[la['rect_xyxy'],ra['rect_xyxy']],
                'scope':'projected same world anchor, not identical screen pixels'}
        rr['same_projected_geometry_source']=True
        rr['same_camera']=left['matrix']==right['matrix']
        rr['same_weather']=same_preset
        continuity.append({'from':left['id'],'to':right['id'],'same_weather':same_preset,
                           'anchor_world':d['focal_point'],'analysis':rr,
                           'meaning':'camera continuity probe' if same_preset else 'intentional weather change'})
    return {'schema':'mossrail.studio-light-direction/v1','backend':render_report,'shots':results,'continuity':continuity,
            'materials':'authored architectural blockout, not a shipped map','volume_kind':'homogeneous bounded integrate with native depth'},images


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--job',required=True);p.add_argument('--zip',action='store_true')
    o=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:
            report,artifacts=shoot(w,decode(w.read(o.job,192*1024)[0]))
        if o.zip:
            b=io.BytesIO()
            with zipfile.ZipFile(b,'w') as z:
                z.writestr(zipfile.ZipInfo('review.json'),encode(report))
                for k,v in sorted(artifacts.items()):z.writestr(zipfile.ZipInfo(k),v)
            import sys
            sys.stdout.buffer.write(b.getvalue())
        else:print(encode(report).decode(),end='')
    except (Fault,OSError,ValueError) as e:
        p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())


if __name__=='__main__':main()
