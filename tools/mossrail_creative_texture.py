"""MossTexture: world-space paint, UV seam witnesses and linear PBR previews."""
import argparse,io,math,sys,zipfile
from collections import defaultdict
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt
from mossrail_document import Workspace,Fault,decode,encode,sha
from mossrail_studio_sprite_replay import source
from mossrail_studio_material_shade import LUT,_shade

ROOT=Path(__file__).resolve().parents[1]
def need(v,msg):
    if not v:raise ValueError(msg)
def shape(v,k):return type(v) is dict and v.keys()==set(k)
def n(x,a,b):return type(x) in (float,int) and math.isfinite(x) and a<=x<=b
def it(x,a,b):return type(x) is int and a<=x<=b
def vec(v,k,a,b):return type(v) is list and len(v)==k and all(n(x,a,b) for x in v)
def norm(v):return v/np.maximum(1e-12,np.linalg.norm(v,axis=-1,keepdims=True))
def srgb(v):return np.where(v<=.0031308,12.92*v,1.055*np.maximum(v,0)**(1/2.4)-.055)
def pack(arr):
    f=io.BytesIO();Image.fromarray(np.uint8(np.rint(np.clip(arr,0,1)*255))).save(f,format='PNG');return f.getvalue()
def texture(ws,d):
    need(shape(d,('pin','rect')) and type(d['rect']) is list and len(d['rect'])==4 and all(it(v,0,4096) for v in d['rect']),
         'Bad generated texture reference.')
    im=source(ws,d['pin']);x,y,w,h=d['rect']
    need(w>=2 and h>=2 and x+w<=im.width and y+h<=im.height,'Texture crop outside pinned image.')
    b=np.asarray(im.crop((x,y,x+w,y+h)).convert('RGB'),dtype=np.uint8)
    return np.asarray(LUT)[b]
def tile_sample(pic,uv):
    h,w,_=pic.shape
    x=(uv[:,0]%1)*w-.5;y=(uv[:,1]%1)*h-.5;xx=np.floor(x).astype(int);yy=np.floor(y).astype(int)
    dx=(x-xx)[:,None];dy=(y-yy)[:,None]
    return ((1-dx)*(1-dy)*pic[yy%h,xx%w]+dx*(1-dy)*pic[yy%h,(xx+1)%w]+
            (1-dx)*dy*pic[(yy+1)%h,xx%w]+dx*dy*pic[(yy+1)%h,(xx+1)%w])
def triplanar(pic,pos,normal,scale):
    coef=np.abs(normal)**4;coef/=np.maximum(1e-10,np.sum(coef,axis=1,keepdims=True))
    return sum(coef[:,k:k+1]*tile_sample(pic,pos[:,axes]*scale) for k,axes in enumerate(((1,2),(0,2),(0,1))))
def raster(pts,depths,size,*,uv_mode=False):
    # Return deterministic face, barycentric weights and overlap witness.
    w,h=size; ids=np.full((h,w),-1,dtype=np.int32);weights=np.zeros((h,w,3));zbuf=np.full((h,w),-np.inf);bad=0
    for i,a in enumerate(pts):
        y0,x0=max(0,int(math.floor(a[:,1].min()))),max(0,int(math.floor(a[:,0].min())))
        y1,x1=min(h,int(math.ceil(a[:,1].max()))),min(w,int(math.ceil(a[:,0].max())))
        if y0>=y1 or x0>=x1:continue
        p=a[1:]-a[0];det=np.linalg.det(p)
        if abs(det)<1e-12:continue
        y,x=np.mgrid[y0:y1,x0:x1];xy=np.dstack((x+.5,y+.5))-a[0]
        z=xy@np.linalg.inv(p);b=np.dstack((1-z.sum(axis=2),z))
        ok=np.min(b,axis=2)>=-1e-9
        pixels=ids[y0:y1,x0:x1];zz=zbuf[y0:y1,x0:x1]; bw=weights[y0:y1,x0:x1]
        if uv_mode:
            bad+=int(((pixels>=0)&ok&(np.min(b,axis=2)>1e-7)&(np.min(bw,axis=2)>1e-7)).sum())
            mask=ok&(pixels<0)
        else:
            s=b@depths[i];mask=ok&(s>zz);zz[mask]=s[mask]
        pixels[mask]=i;bw[mask]=b[mask]
    return ids,weights,bad
def run(ws,d):
    need(shape(d,('mesh','surface','stencil','size','scale','materials','layers','lights','stitch_tests'))
         and it(d['size'],32,256) and n(d['scale'],.1,32),'Invalid texture job.')
    surf=texture(ws,d['surface']);stencil=texture(ws,d['stencil']);size=d['size']
    m=d['mesh'];need(shape(m,('vertices','triangles','face_uv','materials')) and type(m['vertices']) is list
          and 3<=len(m['vertices'])<=4096 and all(vec(x,3,-1000,1000) for x in m['vertices']) and type(m['triangles']) is list
          and 1<=len(m['triangles'])<=384 and all(type(q) is list and len(q)==3 and len(set(q))==3 and all(it(i,0,len(m['vertices'])-1) for i in q) for q in m['triangles']),
         'Invalid mesh for painting.')
    tt=len(m['triangles'])
    need(type(m['face_uv']) is list and len(m['face_uv'])==tt and all(type(q) is list and len(q)==3 and all(vec(x,2,0,1) for x in q) for q in m['face_uv'])
         and type(m['materials']) is list and len(m['materials'])==tt and type(d['materials']) is dict and all(x in d['materials'] for x in m['materials']),
         'Invalid paint UV/material regions.')
    for a in d['materials'].values():
        need(shape(a,('roughness','metal','ao','height')) and all(n(q,0,1) for q in a.values()),'PBR material channels outside limits.')
    v,f,uv=np.array(m['vertices']),np.array(m['triangles']),np.array(m['face_uv']);p=v[f];mat=m['materials']
    face_norm=norm(np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0]))
    need(np.min(np.linalg.norm(face_norm,axis=1))>.999,'Degenerate world triangle.')
    vert_norm=np.zeros_like(v,dtype=float)
    for i in range(3):np.add.at(vert_norm,f[:,i],face_norm)
    vert_norm=norm(vert_norm)
    cr=np.zeros(len(v));ne=defaultdict(set)
    for i,tri in enumerate(f):
        for q in tri:ne[q].add(i)
    for k,faces in ne.items():cr[k]=max(1-np.clip(np.dot(face_norm[j],vert_norm[k]),-1,1) for j in faces)*.5
    layers=d['layers'];need(type(layers) is list and 1<=len(layers)<=16,'Invalid paint layers.')
    for a in layers:
        need(shape(a,('id','center','radius','opacity','albedo','roughness','metal','height','material','curvature_min','stencil'))
             and vec(a['center'],3,-1000,1000) and n(a['radius'],.0001,100) and n(a['opacity'],0,1)
             and vec(a['albedo'],3,0,1) and all(n(a[k],0,1) for k in ('roughness','metal','height','curvature_min'))
             and (a['material'] is None or a['material'] in d['materials']) and type(a['stencil']) is bool,'Invalid paint layer.')
    def evaluate(face,b):
        ps=np.sum(p[face]*b[:,:,None],axis=1)
        nn=norm(np.sum(vert_norm[f[face]]*b[:,:,None],axis=1));curve=np.sum(cr[f[face]]*b,axis=1)
        base=triplanar(surf,ps,nn,d['scale']);mat_id=[mat[j] for j in face]
        prop=np.array([[d['materials'][j][k] for k in ('roughness','metal','ao','height')] for j in mat_id])
        pr={}; entries=np.array(mat_id)
        for l in layers:
            c=np.asarray(l['center']);r=l['radius'];dist=np.linalg.norm(ps-c,axis=1)
            amount=np.minimum(1,np.maximum(0,(r-dist)/max(1e-8,r*.35)))*l['opacity']
            if l['stencil']:amount*=tile_sample(stencil,ps[:,:2]*d['scale']).mean(1)
            amount*=curve>=l['curvature_min']
            if l['material'] is not None:amount*=entries==l['material']
            mask=amount[:,None]
            base=base*(1-mask)+np.array(l['albedo'])*mask
            prop[:,[0,1,3]]=prop[:,[0,1,3]]*(1-mask)+np.array([l['roughness'],l['metal'],l['height']])*mask
            pr[l['id']]=int(np.count_nonzero(amount))
        return np.concatenate([base,prop,nn],axis=1),pr
    uvpx=uv*size
    ids,barys,bad=raster(uvpx,None,(size,size),uv_mode=True)
    need(bad==0 and np.any(ids>=0),'Occupied UV mapping overlaps.')
    mask=ids>=0; val,perf=evaluate(ids[mask],barys[mask]);atlas=np.zeros((size,size,val.shape[1]))
    atlas[mask]=val
    dist,idx=distance_transform_edt(~mask,return_indices=True)
    fill=(dist<=4)&(~mask)
    atlas[fill]=atlas[idx[0][fill],idx[1][fill]]
    def chan(x):
        levels={}
        for lev in range(3):
            k=2**lev;n0=(size//k)*k;mips=x[:n0,:n0].reshape(n0//k,k,n0//k,k,-1).mean(axis=(1,3))
            if x.shape[-1]==3 and normal_mode[0]:mips=norm(mips)*.5+.5
            if mips.shape[-1]==1:mips=mips[:,:,0]
            levels[lev]=pack(mips)
        return levels
    out={}
    normal_mode=[False]
    for name,j in [('albedo',slice(0,3)),('roughness',slice(3,4)),('metallic',slice(4,5)),('ao',slice(5,6)),
                   ('height',slice(6,7)),('normal-world',slice(7,10))]:
        render=atlas[:,:,j];normal_mode[0]=name=='normal-world'
        if name=='albedo':
            # Downsample in linear light; encode albedo in sRGB, not channels.
            for lev in range(3):
                k=2**lev;n0=(size//k)*k;a=render[:n0,:n0].reshape(n0//k,k,n0//k,k,3).mean(axis=(1,3))
                out[f'{name}-{lev}.png']=pack(srgb(a))
        else:
            for lev,val_ in chan(render).items():out[f'{name}-{lev}.png']=val_
    # Render the actual mesh surface under two directional light rigs.
    screen=norm(np.array([[1.,.22,.24],[-.2,1.,.4],[.1,-.6,1.]]))
    cam=v@screen.T;lo=cam[:,:2].min(0);hi=cam[:,:2].max(0)
    imsize=(150,104);xy=(cam[:,:2]-lo)/(hi-lo+1e-10)*(np.array(imsize)-8)+4
    fid,bv,_=raster(xy[f],cam[f,2],imsize)
    msk=fid>=0;data,_=evaluate(fid[msk],bv[msk]);light_receipts={}
    need(type(d['lights']) is list and 2<=len(d['lights'])<=4,'At least two verified light profiles required.')
    for l in d['lights']:
        need(shape(l,('id','direction','color','radiance')) and type(l['id']) is str and l['id'].isalnum()
             and vec(l['direction'],3,-1,1) and np.linalg.norm(l['direction'])>0 and vec(l['color'],3,0,1)
             and n(l['radiance'],.05,16),'Bad PBR light profile.')
        li=norm(np.asarray(l['direction']));half=norm(li+np.array([0,0,1]))
        rgb=np.zeros((imsize[1],imsize[0],3),dtype=np.uint8);rgb[:]=[18,26,37]
        rgb[msk]=np.array([_shade(k[:3],k[7:10],li,half,k[3],k[4],k[5],'pbr',l['color'],l['radiance'],1) for k in data])
        out[l['id']+'-preview.png']=pack(rgb/255)
    seams=[]
    for e in d['stitch_tests']:
        need(shape(e,('faces','edge')) and type(e['faces']) is list and len(e['faces'])==2
             and all(it(k,0,tt-1) for k in e['faces']) and type(e['edge']) is list and len(e['edge'])==2
             and all(it(k,0,len(v)-1) for k in e['edge']),'Bad seam probe.')
        A,B=e['faces'];ids_=e['edge']
        need(all(k in f[A] and k in f[B] for k in ids_),'Expected paired UV edge.')
        samples=np.linspace(.15,.85,8);fb=[];atlas_reads=[]
        for i in (A,B):
            q=np.zeros((8,3))
            q[:,list(f[i]).index(ids_[0])]=1-samples;q[:,list(f[i]).index(ids_[1])]=samples
            val,_=evaluate(np.full(8,i),q);fb.append(val)
            # Compare the actual baked atlas just inside each island boundary.
            cp=q*.96+.04/3
            pos=np.clip((cp@uv[i]*size).astype(int),0,size-1)
            atlas_reads.append(atlas[pos[:,1],pos[:,0]])
        seams.append({'faces':[A,B],'sample_pairs':8,'world_equal_max':float(np.max(abs(fb[0]-fb[1]))),
            'atlas_albedo_delta_max':float(np.max(abs(atlas_reads[0][:,:3]-atlas_reads[1][:,:3])))})
    return {'schema':'mossrail.mosstexture/v1','size':size,'generated_source_sha256':d['surface']['pin']['sha256'],
            'painted_texels_by_layer':perf,'uv_overlaps':bad,'padding_texels':int(fill.sum()),'mip_levels':3,
            'seams':seams,'lights':{l['id']:sha(out[l['id']+'-preview.png']) for l in d['lights']},
            'plan_planes':'triplanar with linear color, UV-clipped world paint, world-space normal output'},out
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',required=True);p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:r,files=run(w,decode(w.read(a.job,192*1024)[0]))
        if not a.zip:sys.stdout.buffer.write(encode(r));return 0
        f=io.BytesIO()
        with zipfile.ZipFile(f,'w',zipfile.ZIP_DEFLATED) as z:
            for k,v in sorted({**files,'report.json':encode(r)}.items()):z.writestr(k,v)
        sys.stdout.buffer.write(f.getvalue());return 0
    except (Fault,OSError,ValueError,TypeError,KeyError,np.linalg.LinAlgError) as e:p.exit(2,encode(e.data if isinstance(e,Fault) else {'error':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
