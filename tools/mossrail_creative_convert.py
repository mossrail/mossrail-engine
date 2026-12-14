"""Orthographic sprite bake, silhouette extrusion and bounded visual hull."""
import argparse,collections,json,math
from pathlib import Path
import numpy as np
from scipy.ndimage import binary_dilation
from PIL import Image
from mossrail_creative_hybrid import render,Camera,load_image,integer,scalar
from mossrail_creative_color import quantize,delta
from mossrail_creative_rig3d import check,vec

VIEWS=('front','right','back','left','top','bottom')
def projected(occ,view):
    if view in ('front','back'):
        a=occ.any(axis=1).T[::-1]
    elif view in ('left','right'):
        a=occ.any(axis=0).T[::-1]
    else:a=occ.any(axis=2).T[::-1]
    return a[:,::-1] if view in ('back','left') else a[::-1] if view=='bottom' else a
def mask(root,p):
    data=load_image(root,p)
    if np.all(data[:,:,3]==255):return data[:,:,:3].max(2)>127
    return data[:,:,3]>127
def hull(d,root,extrude=False):
    nx,ny,nz=d['shape'];[integer(n,2,72) for n in (nx,ny,nz)]
    maps=d['silhouettes']
    check(set(maps)<=set(VIEWS) and (list(maps)==['front'] if extrude else len(maps)>=2),'invalid visual hull views')
    shape=(nx,ny,nz);u,v,w=np.indices(shape)
    size=scalar(d.get('voxel_size',1),.001,10)
    origin=np.asarray(vec(d.get('origin',[0,0,0]),3))
    packed=np.ones(shape,dtype=bool); refs={}
    expected={'front':(nz,nx),'back':(nz,nx),'right':(nz,ny),'left':(nz,ny),'top':(ny,nx),'bottom':(ny,nx)}
    corners={'front':(u,nz-1-w),'right':(v,nz-1-w),'back':(nx-1-u,nz-1-w),
             'left':(ny-1-v,nz-1-w),'top':(u,ny-1-v),'bottom':(u,v)}
    for k,path in maps.items():
        im=mask(root,path);check(im.shape==expected[k] and im.any(),'reference dimensions do not match aligned world')
        x,y=corners[k];packed&=im[y,x];refs[k]=im
    count=int(packed.sum());check(count>0,'references have no common solid')
    check(count<=200000,'visual hull solid budget exceeded')
    vertices=[];xys={};tri=[]
    configs=[
      ((-1,0,0),[(0,0,0),(0,0,1),(0,1,1),(0,1,0)]),((1,0,0),[(1,0,0),(1,1,0),(1,1,1),(1,0,1)]),
      ((0,-1,0),[(0,0,0),(1,0,0),(1,0,1),(0,0,1)]),((0,1,0),[(0,1,0),(0,1,1),(1,1,1),(1,1,0)]),
      ((0,0,-1),[(0,0,0),(0,1,0),(1,1,0),(1,0,0)]),((0,0,1),[(0,0,1),(1,0,1),(1,1,1),(0,1,1)])]
    for p in np.argwhere(packed):
        for direction,quad in configs:
            q=p+direction
            if all(0<=x<n for x,n in zip(q,shape)) and packed[tuple(q)]:continue
            ids=[]
            for corner in quad:
                k=tuple(map(int,p+corner));i=xys.get(k)
                if i is None:
                    i=len(vertices);vertices.append((origin+np.asarray(k)*size).tolist());xys[k]=i
                ids.append(i)
            tri.extend(([ids[0],ids[1],ids[2]],[ids[0],ids[2],ids[3]]))
            check(len(tri)<=200000,'visual hull surface budget exceeded')
    ratios={}
    for k,im in refs.items():
        found=projected(packed,k);ratios[k]=float((found&im).sum()/(found|im).sum())
    return {'vertices':vertices,'triangles':tri,'occupied_voxels':count,'reprojection_iou':ratios,
            'assumption':'constant extrusion depth' if extrude else 'visual hull upper bound; hidden concavities, geometry and textures are unknown'}
def sprites(d,root,out):
    w,h=d['size'];count=integer(d['directions'],2,16)
    frames=d['frames'];check(1<=len(frames)<=24 and h*w*count*len(frames)<=4_000_000,'spritesheet pixel budget')
    scale=scalar(d['pixels_per_unit'],1,1024);pitch=math.radians(scalar(d.get('elevation_deg',12),-80,80))
    pivot=vec(d['pivot'],3);duration=[integer(f['duration_ms'],1,10000) for f in frames]
    border=integer(d.get('outline',1),0,3);colors=integer(d.get('palette_size',24),2,96)
    masksets=[];renderings=[];depth=[];normal=[];slots=[];colors_hist=collections.Counter()
    for angle in range(count):
        az=2*math.pi*angle/count
        dr=[math.sin(az)*math.cos(pitch),-math.cos(az)*math.cos(pitch),math.sin(pitch)]
        c={'focus':pivot,'towards_eye':dr,'pixels_per_unit':scale}
        for i,f in enumerate(frames):
            desc={'size':[w,h],'camera':c,'light':d.get('light',[-.5,-.5,1]),
                  'layers':[dict(m,kind='mesh') for m in f['meshes']]}
            rgba,ids,z,n,report=render(desc,root)
            sel=ids>0;check(sel.any(),'view is empty')
            if border:check(not (sel[:border].any() or sel[-border:].any() or sel[:,:border].any() or sel[:,-border:].any()),'frame clips requested outline')
            edge=binary_dilation(sel,iterations=border)&~sel if border else np.zeros_like(sel)
            cols=rgba[:,:,:3][sel]; arr,k=np.unique(cols,axis=0,return_counts=True)
            for rgb,nc in zip(arr,k):colors_hist[tuple(map(int,rgb))]+=int(nc)
            renderings.append(rgba);depth.append(z);normal.append(n);masksets.append((sel,edge))
            slots.append({'direction':angle,'time_ms':sum(duration[:i]),'duration_ms':duration[i],
                           'rectangle':[i*w,angle*h,w,h],'pivot':[w/2,h/2]})
    locked=(10,14,24)
    pal=quantize(colors_hist,colors-int(border>0),'median-cut','oklab')
    mapping={k:min(pal,key=lambda p:(delta(p,k,'oklab'),p)) for k in colors_hist}
    full=np.zeros((h*count,w*len(frames),4),np.uint8); normpack=np.zeros_like(full)
    zbuf=np.zeros(full.shape[:2],np.uint16)
    low=min(float(z[m].min()) for z,(m,_) in zip(depth,masksets))
    high=max(float(z[m].max()) for z,(m,_) in zip(depth,masksets))
    for rgba,z,n,(m,b),slot in zip(renderings,depth,normal,masksets,slots):
        x,y,*_=slot['rectangle'];S=np.s_[y:y+h,x:x+w]
        toned=rgba.copy();toned[m,:3]=[mapping[tuple(v)] for v in rgba[m,:3]]
        toned[b]=[*locked,255]
        full[S]=toned
        normpack[S][m,:3]=np.clip(np.rint((n[m]*.5+.5)*255),0,255).astype(np.uint8)
        normpack[S][m,3]=255
        zbuf[S][m]=np.clip(np.rint(1+(z[m]-low)*65534/max(1e-12,high-low)),1,65535).astype(np.uint16)
    Image.fromarray(full).save(out/'sprites.png');Image.fromarray(normpack).save(out/'normals.png')
    Image.fromarray(zbuf).save(out/'depth.png')
    return {'slots':slots,'common_depth_range':[low,high],'palette':[list(p) for p in sorted(set(pal+([locked] if border else [])))],
            'outline_pixels':sum(int(b.sum()) for _,b in masksets),'direction_count':count,'normal_space':'world'}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('verb',choices=['sprites','extrude','hull']);p.add_argument('input',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    try:
        check(a.input.stat().st_size<8*1024*1024,'conversion input budget exceeded')
        d=json.loads(a.input.read_text());root=a.input.resolve().parent
        if a.verb=='sprites':
            a.output.mkdir();r=sprites(d,root,a.output);path=a.output/'manifest.json'
        else:r=hull(d,root,a.verb=='extrude');path=a.output
        with path.open('x') as dst:json.dump(r,dst,allow_nan=False,separators=(',',':'))
    except (ValueError,KeyError,TypeError,OSError) as e:p.exit(2,'MossConvert: '+str(e)+'\n')
