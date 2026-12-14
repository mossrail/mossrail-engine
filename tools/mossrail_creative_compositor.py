"""Moss compositing: pass-typed scene-linear graph, PNG sequences and video."""
import argparse,base64,hashlib,io,json,math,re,subprocess
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates
from mossrail_creative_rig3d import check,vec

CHANNELS={'color':4,'depth':1,'normals':3,'ids':1,'motion':2,'mask':1}
OPS={'over':(('color','color'),'color'),'grade':(('color',),'color'),
 'mask-id':(('ids',),'mask'),'mask-normal':(('normals',),'mask'),'mask-depth':(('depth',),'mask'),
 'apply-mask':(('color','mask'),'color'),'bloom':(('color',),'color'),
 'dof':(('color','depth'),'color'),'motion-blur':(('color','motion'),'color')}
FF=['/usr/bin/ffmpeg','-nostdin','-v','error','-threads','1','-filter_threads','1','-protocol_whitelist','file,pipe']
def scalar(v,lo,hi):
    check(type(v) in (float,int) and lo<=v<=hi,'parameter out of range');return v
def integer(v,lo,hi):
    check(type(v) is int and lo<=v<=hi,'integer out of range');return v
def gamut(x):return np.where(x<=.0031308,12.92*x,1.055*np.power(np.maximum(x,0),1/2.4)-.055)
def linear(x):return np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4)
def rgba_to_linear(x):
    b=np.asarray(x,dtype=np.float32)/255
    return np.concatenate((linear(b[:,:,:3])*b[:,:,3:4],b[:,:,3:4]),axis=2)
def png(arr):
    a=np.clip(arr[:,:,3:4],0,1)
    straight=np.divide(arr[:,:,:3],a,out=np.zeros_like(arr[:,:,:3]),where=a>1e-8)
    out=np.clip(np.rint(np.concatenate((gamut(straight),a),axis=2)*255),0,255).astype(np.uint8)
    f=io.BytesIO();Image.fromarray(out).save(f,format='PNG',compress_level=6);return f.getvalue()
def checked_path(root,name):
    p=Path(name);check(not p.is_absolute() and '..' not in p.parts,'source must be relative to the job')
    p=(root/p).resolve();check(p.is_relative_to(root) and p.is_file() and p.stat().st_size<=32*1024*1024,'source exceeds file boundary')
    return p
def decode(root,s,i,size):
    w,h=size; kind=s['kind'];chan=CHANNELS[kind]
    names=s.get('sequence')
    if names is not None:
        check(isinstance(names,list) and len(names)<=96 and i<len(names),'sequence missing frame')
        name=names[i]
    else:name=s['file']
    p=checked_path(root,name)
    codec=s['format']
    if codec=='npy':
        a=np.load(p,allow_pickle=False)
        if a.ndim==2:a=a[:,:,None]
        check(a.dtype.kind in 'bifu' and a.shape==(h,w,chan),'invalid input pass shape')
        a=a.astype(np.float32)
        if kind=='color' and s.get('straight'):a[:,:,:3]*=a[:,:,3:4]
    elif codec=='png':
        check(kind=='color','PNG requires color input; use NPY/EXR for other passes')
        with Image.open(p) as in_:
            check(in_.size==(w,h),'unexpected PNG dimensions')
            a=rgba_to_linear(in_.convert('RGBA'))
    elif codec=='exr':
        head=subprocess.check_output(['/usr/bin/ffprobe','-v','error','-protocol_whitelist','file,pipe','-f','exr_pipe','-select_streams','v:0','-show_entries','stream=width,height','-of','json',str(p)],timeout=5)
        q=json.loads(head)['streams'][0];check((q['width'],q['height'])==(w,h),'unexpected EXR dimensions')
        b=subprocess.check_output([*FF,'-f','exr_pipe','-i',str(p),'-frames:v','1','-f','rawvideo','-pix_fmt','gbrapf32le','-threads','1','-'],timeout=10)
        a=np.frombuffer(b,'<f4').reshape(4,h,w)[[2,0,1,3]].transpose(1,2,0)[:,:,:chan].copy()
        if kind=='depth':a=np.minimum(a,1e6)
        if kind=='color' and s.get('straight'):a[:,:,:3]*=a[:,:,3:4]
    elif codec=='video':
        check(kind=='color' and names is None and p.suffix.lower() in ('.mp4','.webm'),'video source requires one MP4 or WebM color clip')
        start=integer(s.get('start',0),0,300)
        b=subprocess.check_output([*FF,'-f','mov' if p.suffix.lower()=='.mp4' else 'matroska','-i',str(p),'-an','-vf',f'select=eq(n\\,{start+i}),scale={w}:{h}:flags=bilinear',
           '-frames:v','1','-f','rawvideo','-pix_fmt','rgba','-threads','1','-'],timeout=12)
        check(len(b)==w*h*4,'video source is missing a requested frame')
        a=rgba_to_linear(np.frombuffer(b,'u1').reshape(h,w,4))
    else:raise ValueError('unknown pass format')
    check(np.isfinite(a).all() and np.abs(a).max()<=1e6,'nonfinite pass or out-of-range sample')
    if kind in ('mask','color'):
        alpha=a[:,:,-1];check(alpha.min()>=-1e-5 and alpha.max()<=1+1e-5,'alpha outside [0,1]')
    if kind=='ids':check(np.all(np.abs(a-np.rint(a))<1e-4),'object IDs are not integral')
    return a.astype(np.float32,copy=False)
def gaussian(a,s):return gaussian_filter(a,(s,s,0),mode='nearest',truncate=3)
def effects(op,inputs,p):
    a=inputs[0]
    if op=='over':
        return a+inputs[1]*(1-a[:,:,3:4])
    if op=='grade':
        exp=scalar(p.get('exposure',0),-10,10);gain=np.array(vec(p.get('gain',[1,1,1]),3))
        sat=scalar(p.get('saturation',1),0,5)
        lum=np.sum(a[:,:,:3]*[.2126,.7152,.0722],axis=2,keepdims=True)
        clr=(lum+(a[:,:,:3]-lum)*sat)*gain*2**exp
        return np.concatenate((clr,a[:,:,3:4]),axis=2)
    if op=='mask-id':return np.isclose(a,integer(p['id'],0,100000),atol=1e-5,rtol=0).astype(np.float32)
    if op=='mask-depth':
        lo=scalar(p['near'],0,1e6);hi=scalar(p['far'],lo,1e6)
        return ((a>=lo)&(a<=hi)).astype(np.float32)
    if op=='mask-normal':
        u=np.asarray(vec(p['direction'],3));l=np.linalg.norm(u);check(l>0,'normal direction cannot be zero')
        th=scalar(p['cosine'],-1,1);length=np.linalg.norm(a,axis=2,keepdims=True)
        return ((length>1e-7)&(np.sum(a*(u/l),axis=2,keepdims=True)>=th*length)).astype(np.float32)
    if op=='apply-mask':return a*np.clip(inputs[1],0,1)
    if op=='bloom':
        blur=scalar(p['sigma'],.3,15);threshold=scalar(p['threshold'],0,50);amount=scalar(p['amount'],0,8)
        glow=gaussian(np.maximum(0,a[:,:,:3]-threshold*a[:,:,3:4]),blur)
        b=a.copy();b[:,:,:3]+=glow*amount*a[:,:,3:4];return b
    if op=='dof':
        z=inputs[1];focus=scalar(p['focus'],.001,1e5);ap=scalar(p['strength'],0,12)
        radius=np.clip(ap*np.abs(z-focus)/np.maximum(focus,z),0,10)
        out=np.zeros_like(a);q=np.clip(radius/2,0,5)
        for level in range(6):
            v=a if level==0 else gaussian(a,level*1.25)
            out+=v*np.maximum(0,1-np.abs(q-level))
        return out
    if op=='motion-blur':
        v=np.clip(inputs[1],-64,64);amount=scalar(p['amount'],0,2);taps=integer(p.get('samples',9),3,21)
        h,w=a.shape[:2];yy,xx=np.indices((h,w),dtype=np.float32)
        total=np.zeros_like(a)
        for t in np.linspace(-.5,.5,taps)*amount:
            q=[yy+t*v[:,:,1],xx+t*v[:,:,0]]
            total+=np.stack([map_coordinates(a[:,:,c],q,order=1,mode='constant',cval=0,prefilter=False) for c in range(4)],axis=2)
        return total/taps
    raise ValueError('unknown compositor operation')

def graph(d):
    w,h=d['size'];integer(w,16,1024);integer(h,16,1024)
    count=integer(d['frames'],1,96);check(w*h*count<=16_000_000,'frame pixel budget exceeded')
    nodes=d['nodes'];outputs=d['outputs']
    check(1<=len(nodes)<=64 and 1<=len(outputs)<=12 and 'beauty' in outputs,'invalid graph size/output')
    ids=(*nodes,*outputs);check(all(re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,31}',k) for k in ids),'invalid node names')
    types={}; visiting=set()
    def type_of(k):
        if k in types:return types[k]
        check(k in nodes and k not in visiting,'missing or cyclic input');visiting.add(k)
        n=nodes[k];op=n['op']
        if op=='source':
            t=n['kind'];check(t in CHANNELS,'unknown source pass kind')
        else:
            check(op in OPS,'unknown operation')
            ports,t=OPS[op]
            check(tuple(type_of(i) for i in n['inputs'])==ports,'incompatible pass')
        types[k]=t;visiting.remove(k);return t
    for k in nodes:type_of(k)
    check(type_of(outputs['beauty'])=='color','beauty requires color')
    for k in outputs.values():type_of(k)
    return types

def render(d,root,out,preview):
    types=graph(d);count=d['frames'];size=d['size'];nodes=d['nodes']
    if preview is not None:start,stop=integer(preview,0,count-1),preview+1
    else:start,stop=0,count
    out.mkdir()
    records=[]; preview_png=None
    for frame in range(start,stop):
        mem={}
        def calc(k):
            if k not in mem:
                v=nodes[k];op=v['op']
                a=decode(root,v,frame,size) if op=='source' else effects(op,[calc(i) for i in v['inputs']],v.get('params',{}))
                check(np.isfinite(a).all() and np.abs(a).max()<=1e7,'compositor output exceeds numeric budget')
                mem[k]=a
            return mem[k]
        ticket={}
        for label,k in d['outputs'].items():
            a=calc(k);name=f'{label}-{frame:04d}'
            with (out/(name+'.npy')).open('xb') as f:np.save(f,a,allow_pickle=False)
            ticket[label]={'kind':types[k],'sha256':hashlib.sha256(a.astype('<f4').tobytes()).hexdigest()}
            if types[k]=='color':
                b=png(a);(out/(name+'.png')).write_bytes(b);ticket[label]['png_sha256']=hashlib.sha256(b).hexdigest()
                if preview is not None and label=='beauty':preview_png=base64.b64encode(b).decode()
        records.append({'frame':frame,'passes':ticket})
    if preview is None and d.get('video',False):
        fps=integer(d.get('fps',24),1,60)
        subprocess.run([*FF,'-framerate',str(fps),'-i',str(out/'beauty-%04d.png'),
            '-vf','pad=ceil(iw/2)*2:ceil(ih/2)*2','-an','-c:v','libx264','-pix_fmt','yuv420p',
            '-threads','1',str(out/'beauty.mp4')],check=True,timeout=30)
    result={'frames':records,'preview_png_base64':preview_png,'encoding':'linear premultiplied float; straight sRGB PNG; optional opaque MP4'}
    (out/'report.json').write_text(json.dumps(result,indent=2)+'\n')
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('output',type=Path);p.add_argument('--preview',type=int);a=p.parse_args()
    try:
        check(a.job.stat().st_size<=2*1024*1024,'graph input exceeds budget')
        data=json.loads(a.job.read_text());print(json.dumps(render(data,a.job.resolve().parent,a.output,a.preview)))
    except (TypeError,ValueError,KeyError,OSError,subprocess.SubprocessError) as e:p.exit(2,'MossCompositor: '+str(e)+'\n')
