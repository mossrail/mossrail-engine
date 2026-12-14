"""Mossrail hybrid studio: native ortho pixel grid shared by image and 3D layers."""
import argparse,json,hashlib
from pathlib import Path
import numpy as np
from PIL import Image
from mossrail_creative_rig3d import check,vec

def unit(v):
    v=np.asarray(v,dtype=float);l=np.linalg.norm(v)
    check(l>1e-12,'zero view/light direction');return v/l
def scalar(x,a,b):
    check(type(x) in (float,int) and a<=x<=b,'value outside hybrid range');return x
def integer(x,a,b):
    check(type(x) is int and a<=x<=b,'integer outside hybrid range');return x
class Camera:
    def __init__(self,d,size):
        self.size=np.asarray(size,dtype=float); self.origin=np.asarray(vec(d['focus'],3))
        self.to_eye=unit(vec(d['towards_eye'],3)); side=np.cross([0,0,1],self.to_eye)
        self.right=unit(side) if np.linalg.norm(side)>1e-12 else np.array([1.,0.,0.]);self.up=np.cross(self.to_eye,self.right)
        self.scale=scalar(d['pixels_per_unit'],1,1024)
    def project(self,p):
        p=np.asarray(p,dtype=float)-self.origin
        return np.stack((p@self.right*self.scale+self.size[0]/2,p@(-self.up)*self.scale+self.size[1]/2,p@self.to_eye),axis=-1)
def load_image(root,path):
    p=Path(path);check(not p.is_absolute() and '..' not in p.parts,'asset must be relative')
    p=(root/p).resolve();check(p.is_relative_to(root) and p.is_file() and p.stat().st_size<=8*1024*1024,'asset unavailable')
    with Image.open(p) as im:
        check(im.width*im.height<=6_000_000,'asset pixel budget')
        return np.asarray(im.convert('RGBA'))
def layer(w,h):
    return (np.full((h,w),-np.inf,dtype=np.float32),np.zeros((h,w,4),dtype=np.float32),
            np.zeros((h,w),dtype=np.uint16),np.zeros((h,w,3),dtype=np.float32))
def points_triangle(patch,q):
    a,b,c=q;u=b[:2]-a[:2];v=c[:2]-a[:2];det=u[0]*v[1]-u[1]*v[0]
    if abs(det)<1e-8:return None
    r=patch-a[:2];bary=(r[:,:,0]*v[1]-r[:,:,1]*v[0])/det;tri=(u[0]*r[:,:,1]-u[1]*r[:,:,0])/det
    return (bary>=-1e-6)&(tri>=-1e-6)&(bary+tri<=1+1e-6),a[2]+bary*(b[2]-a[2])+tri*(c[2]-a[2])
def fill_surface(dst,q,rgba,ident,N,shadow_test=None):
    depth,color,ids,normals=dst;h,w=depth.shape
    x0=max(0,int(np.floor(q[:,0].min())));x1=min(w,int(np.ceil(q[:,0].max())))
    y0=max(0,int(np.floor(q[:,1].min())));y1=min(h,int(np.ceil(q[:,1].max())))
    if x1<=x0 or y1<=y0:return
    yy,xx=np.indices((y1-y0,x1-x0)); patch=np.stack((xx+x0+.5,yy+y0+.5),axis=-1)
    hit=points_triangle(patch,q)
    if hit is None:return
    m,z=hit;s=np.s_[y0:y1,x0:x1];m&=z>depth[s]+1e-7
    depth[s][m]=z[m];color[s][m]=rgba;ids[s][m]=ident;normals[s][m]=N
    if shadow_test is not None:
        hit=(m & shadow_test[s]);color[s][hit,:3]*=.53

def render(doc,root):
    w,h=doc['size'];integer(w,24,512);integer(h,24,512);cam=Camera(doc['camera'],[w,h]);entities=doc['layers']
    check(1<=len(entities)<=40 and len(entities)*w*h<=7_000_000,'hybrid layer pixel budget')
    bg=np.asarray(vec(doc.get('background',[0,0,0,0]),4));check(np.all((bg>=0)&(bg<=1)),'invalid background')
    sun=unit(vec(doc['light'],3));check(sun[2]>.08,'light must be above ground')
    mesh_rows=[]; floor=scalar(doc.get('receiver_z',0),-100,100)
    shadow=layer(w,h)
    for i,d in enumerate(entities,1):
        if d['kind']!='mesh':continue
        v=np.array([vec(p,3) for p in d['vertices']])
        check(3<=len(v)<=8192 and 1<=len(d['triangles'])<=16384,'mesh limits')
        tint=np.array(vec(d['rgba'],4));check(np.all((0<=tint)&(tint<=1)),'invalid layer color')
        check(not d.get('receives_shadow') or np.max(np.abs(v[:,2]-floor))<1e-8,'flat shadow receiver must lie on declared plane')
        projected=cam.project(v);out=[]
        for ids in d['triangles']:
            check(len(ids)==3 and all(type(j) is int and 0<=j<len(v) for j in ids) and len(set(ids))==3,'invalid triangle')
            a,b,c=v[ids];N=unit(np.cross(b-a,c-a));shade=.35+.65*max(0,N@sun)
            out.append((projected[ids],N,np.r_[tint[:3]*shade,tint[3]]))
            if d.get('casts_shadow'):
                p=v[ids];q=p-((p[:,2]-floor)/sun[2])[:,None]*sun
                fill_surface(shadow,cam.project(q),[0,0,0,.5],i,[0,0,1])
        mesh_rows.append((i,d,out))
    rows={i:(d,out) for i,d,out in mesh_rows}
    df=[]; colors=[]; labels=[]; normal_frames=[]; metadata={}
    for i,d in enumerate(entities,1):
        data=layer(w,h);kind=d['kind'];depth,color,ids,normals=data
        if kind=='mesh':
            for q,N,c in rows[i][1]:fill_surface(data,q,c,i,N,shadow[2]>0 if d.get('receives_shadow') else None)
        elif kind in ('sprite','plate'):
            image=load_image(root,d['file'])
            if 'region' in d:
                r=d['region'];check(len(r)==4 and all(type(v) is int for v in r),'invalid source rectangle')
                x,y,rw,rh=r
                check(0<=x<x+rw<=image.shape[1] and 0<=y<y+rh<=image.shape[0],'invalid source rectangle')
                image=image[y:y+rh,x:x+rw]
            ih,iw=image.shape[:2]
            if kind=='sprite':
                q=cam.project(vec(d['position'],3));k=integer(d.get('native_scale',1),1,8)
                ax,ay=vec(d.get('anchor',[0,0]),2)
                left,top=[int(np.floor(z+.5)) for z in (q[0]-ax*k,q[1]-ay*k)];depth_base=float(q[2])
                N=cam.to_eye;lit=.6+.4*max(0,N@sun) if d.get('lit',True) else 1
            else:
                shift=cam.project(vec(d.get('origin',[0,0,0]),3))-np.array([w/2,h/2,0]);par=scalar(d.get('parallax',1),0,2)
                x,y=vec(d.get('screen',[0,0]),2);left,top=[int(np.floor(v+.5)) for v in [x+par*shift[0],y+par*shift[1]]]
                depth_base=scalar(d['depth'],-1e5,1e5);N=cam.to_eye;k=1;lit=1
            metadata[str(i)]={'left':left,'top':top,'native_scale':k,'relative_depth':depth_base}
            x0,x1=max(0,left),min(w,left+iw*k);y0,y1=max(0,top),min(h,top+ih*k)
            if x1>x0 and y1>y0:
                iy=(np.arange(y0,y1)-top)//k;ix=(np.arange(x0,x1)-left)//k
                values=image[np.ix_(iy,ix)].astype(np.float32)/255
                values[:,:,:3]*=lit; area=np.s_[y0:y1,x0:x1];valid=values[:,:,3]>0
                color[area][valid]=values[valid];ids[area][valid]=i;normals[area][valid]=N
                dm=d.get('depth_map')
                if dm:
                    m=load_image(root,dm['file']);check(m.shape[:2]==image.shape[:2],'depth map size mismatch')
                    boost=(m[np.ix_(iy,ix)][:,:,0]/255-.5)*scalar(dm['range'],0,20)
                    depth[area][valid]=(depth_base+boost)[valid]
                else:depth[area][valid]=depth_base
        else:raise ValueError('unsupported hybrid layer')
        live=ids>0
        maximum=np.max(0 if not live.any() else color[live,3])
        if maximum>0:df.append(depth);colors.append(color);labels.append(ids);normal_frames.append(normals)
    check(len(df)>0,'nothing in the orthographic frame')
    z=np.stack(df); rgba=np.stack(colors); object_ids=np.stack(labels);norm=np.stack(normal_frames)
    order=np.argsort(z,axis=0,kind='stable');yy,xx=np.indices((h,w))
    prem=np.broadcast_to(np.r_[bg[:3]*bg[3],bg[3]],(h,w,4)).copy()
    out_id=np.zeros((h,w),dtype=np.uint16);out_normal=np.zeros((h,w,3),np.float32);out_z=np.full((h,w),-1e6,np.float32)
    for k in order:
        a=rgba[k,yy,xx];select=a[:,:,3]>.001
        prem=prem*(1-a[:,:,3:4])+a*np.concatenate((np.repeat(a[:,:,3:4],3,2),np.ones((h,w,1))),axis=2)
        out_id[select]=object_ids[k,yy,xx][select];out_normal[select]=norm[k,yy,xx][select];out_z[select]=z[k,yy,xx][select]
    alpha=prem[:,:,3:4];straight=np.divide(prem[:,:,:3],alpha,out=np.zeros_like(prem[:,:,:3]),where=alpha>1e-7)
    r=np.clip(np.rint(np.concatenate((straight,alpha),2)*255),0,255).astype(np.uint8)
    return r,out_id,out_z,out_normal,{'layers':metadata,'shadow_pixels':int((shadow[2]>0).sum()),
                                     'visible_pixels':{str(i):int((out_id==i).sum()) for i in range(1,len(entities)+1)}}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    try:
        check(a.input.stat().st_size<8*1024*1024,'document size limit')
        r,idx,z,n,receipt=render(json.loads(a.input.read_text()),a.input.resolve().parent)
        a.output.mkdir();Image.fromarray(r).save(a.output/'frame.png')
        np.savez_compressed(a.output/'passes.npz',depth=z,object_ids=idx,normals=n)
        (a.output/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    except (ValueError,KeyError,TypeError,OSError) as e:p.exit(2,'MossHybrid: '+str(e)+'\n')
