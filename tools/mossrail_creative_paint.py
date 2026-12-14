"""MossPaint: non-destructive linear filters, localized repair and HDR soft proof."""
import argparse,io,math,sys,zipfile
from pathlib import Path
import numpy as np
from PIL import Image,ImageCms
from mossrail_document import Workspace,Fault,decode,encode,sha
from mossrail_creative_selection import mask_expr
from mossrail_creative_color import linear

ROOT=Path(__file__).resolve().parents[1]
LUT=np.array([linear(i/255) for i in range(256)],dtype=np.float64)
def need(v,msg):
    if not v:raise ValueError(msg)
def shape(v,k):return type(v) is dict and v.keys()==set(k)
def num(x,a,b):return type(x) in (int,float) and math.isfinite(x) and a<=x<=b
def integer(x,a,b):return type(x) is int and a<=x<=b
def vector(x,k,a,b):return type(x) is list and len(x)==k and all(num(v,a,b) for v in x)
def pin(ws,d,cap):
    need(shape(d,('path','sha256')),'Expected pinned source.')
    b=ws.read(d['path'],cap)[0];need(sha(b)==d['sha256'],'Source hash mismatch.')
    return b
def input_png(raw):
    with Image.open(io.BytesIO(raw),formats=['PNG']) as src:
        w,h=src.size;need(w*h<=262144 and not src.is_animated,'Mask image exceeds pixel budget.');img=np.asarray(src.convert('RGBA'),dtype=np.uint8)
    arr=np.concatenate([LUT[img[:,:,:3]],img[:,:,3:4]/255],axis=2)
    return arr,img.tobytes()
def premul(x):return np.concatenate([x[:,:,:3]*x[:,:,3:4],x[:,:,3:4]],axis=2)
def straight(v):
    alpha=np.clip(v[:,:,3:4],0,1)
    rgb=np.divide(np.maximum(v[:,:,:3],0),alpha,where=alpha>1e-10,out=np.zeros_like(v[:,:,:3]))
    return np.concatenate([np.clip(rgb,0,64),alpha],axis=2)
def conv(x,k):
    k=np.array(k,dtype=float);n,m=k.shape;py,px=n//2,m//2
    pad=np.pad(x,((py,py),(px,px),(0,0)),mode='edge')
    out=np.zeros_like(x)
    for j in range(n):
        for i in range(m):
            if k[j,i]:out+=k[j,i]*pad[j:j+x.shape[0],i:i+x.shape[1]]
    return out
def sep(x,k):
    return conv(conv(x,[k]),[[v] for v in k])
def median(x,r):
    need(x.shape[0]*x.shape[1]*(r*2+1)**2<=2_000_000,'Median budget exceeded.')
    p=np.pad(x,((r,r),(r,r),(0,0)),mode='edge')
    h,w,_=x.shape
    return np.median(np.stack([p[j:j+h,i:i+w] for j in range(2*r+1) for i in range(2*r+1)]),axis=0)
def bounds(b,w,h):
    need(type(b) is list and len(b)==4 and all(type(i) is int for i in b),'Bad patch bounds.')
    x,y,a,c=b;need(0<=x<a<=w and 0<=y<c<=h,'Patch outside source.');return x,y,a,c
def operation(x,cmd,ws):
    need(type(cmd) is dict and 'kind' in cmd,'Bad filter operation.')
    k=cmd['kind'];a=x.copy();rgb=a[:,:,:3];h,w,_=a.shape
    if k=='levels':
        need(shape(cmd,('kind','low','high','gamma')) and num(cmd['low'],0,1) and
             num(cmd['high'],0,4) and cmd['low']<cmd['high'] and num(cmd['gamma'],.1,5),'Bad levels.')
        rgb[:]=np.maximum((rgb-cmd['low'])/(cmd['high']-cmd['low']),0)**(1/cmd['gamma'])
    elif k=='curves':
        need(shape(cmd,('kind','points')) and type(cmd['points']) is list and 2<=len(cmd['points'])<=16
             and all(vector(v,2,0,64) for v in cmd['points']) and
             all(a[0]<b[0] for a,b in zip(cmd['points'],cmd['points'][1:])),'Curves must be ordered.')
        xx,yy=zip(*cmd['points']);rgb[:]=np.interp(rgb,xx,yy)
    elif k=='exposure':
        need(shape(cmd,('kind','stops')) and num(cmd['stops'],-8,6),'Exposure ± EV outside limits.')
        rgb*=2.**cmd['stops']
    elif k=='balance':
        need(shape(cmd,('kind','gain','offset')) and vector(cmd['gain'],3,0,8) and vector(cmd['offset'],3,-2,2),'Invalid balance.')
        rgb[:]=rgb*cmd['gain']+cmd['offset']
    elif k=='gradient':
        need(shape(cmd,('kind','axis','from','to','opacity')) and cmd['axis'] in ('horizontal','vertical')
             and vector(cmd['from'],3,0,8) and vector(cmd['to'],3,0,8) and num(cmd['opacity'],0,1),'Bad gradient.')
        t=np.linspace(0,1,w)[None,:,None] if cmd['axis']=='horizontal' else np.linspace(0,1,h)[:,None,None]
        g=np.array(cmd['from'])[None,None,:]*(1-t)+np.array(cmd['to'])[None,None,:]*t
        rgb[:]=rgb*(1-cmd['opacity'])+g*cmd['opacity']
    elif k in ('blur','sharpen'):
        need(shape(cmd,('kind','kernel') if k=='blur' else ('kind','kernel','amount'))
             and type(cmd['kernel']) is list and len(cmd['kernel'])%2==1 and 1<=len(cmd['kernel'])<=15
             and all(num(v,0,64) for v in cmd['kernel']) and sum(cmd['kernel'])>0,'Invalid positive blur kernel.')
        blurred=straight(sep(premul(x),np.array(cmd['kernel'])/sum(cmd['kernel'])))
        if k=='blur':return blurred
        need(num(cmd['amount'],0,4),'Invalid sharpen amount.')
        rgb[:]+=cmd['amount']*(rgb-blurred[:,:,:3])
    elif k=='convolution':
        need(shape(cmd,('kind','kernel','scale','bias')) and type(cmd['kernel']) is list and
             len(cmd['kernel']) in (1,3,5,7) and all(vector(r,len(cmd['kernel']),-32,32) for r in cmd['kernel'])
             and num(cmd['scale'],-16,16) and num(cmd['bias'],-8,8),'Bad convolution.')
        rgb[:]=conv(rgb,cmd['kernel'])*cmd['scale']+cmd['bias']
    elif k=='median':
        need(shape(cmd,('kind','radius')) and integer(cmd['radius'],1,3),'Invalid denoise radius.')
        return straight(median(premul(x),cmd['radius']))
    elif k=='morphology':
        need(shape(cmd,('kind','radius','mode','channel')) and integer(cmd['radius'],1,8) and
             cmd['mode'] in ('erode','dilate') and cmd['channel'] in ('alpha','rgb'),'Invalid morphology.')
        target=a[:,:,3:4] if cmd['channel']=='alpha' else rgb
        r=cmd['radius'];pad=np.pad(target,((r,r),(r,r),(0,0)),mode='edge')
        for j in range(2*r+1):
            for i in range(2*r+1):
                np.maximum(target,pad[j:j+h,i:i+w],out=target) if cmd['mode']=='dilate' else np.minimum(target,pad[j:j+h,i:i+w],out=target)
    elif k in ('clone','heal'):
        need(shape(cmd,('kind','source_rect','target','opacity')) and type(cmd['target']) is list and len(cmd['target'])==2 and
             all(type(n) is int for n in cmd['target']) and num(cmd['opacity'],0,1),'Invalid localized patch.')
        l,t,r,b=bounds(cmd['source_rect'],w,h);u,v=cmd['target'];dx=r-l;dy=b-t
        bounds([u,v,u+dx,v+dy],w,h)
        old=x[v:v+dy,u:u+dx];patch=x[t:b,l:r].copy()
        if k=='heal':
            # Transfer details after removing the clone patch mean by channel
            # and adding the original target ring mean (integer sampling).
            ring=x[max(0,v-1):min(h,v+dy+1),max(0,u-1):min(w,u+dx+1),:3].mean(axis=(0,1))
            patch[:,:,:3]+=ring-patch[:,:,:3].mean(axis=(0,1))
            patch[:,:,3]=old[:,:,3]
        op=cmd['opacity'];a[v:v+dy,u:u+dx]=straight(premul(old)*(1-op)+premul(patch)*op)
    elif k=='compose-hdr':
        need(shape(cmd,('kind','overlay','exposure_ev','opacity')) and num(cmd['exposure_ev'],-8,6) and
             num(cmd['opacity'],0,1) and ws is not None,'Bad HDR overlay.')
        surf,_=input_png(pin(ws,cmd['overlay'],4*1024*1024))
        need(surf.shape==a.shape,'HDR overlay must share native dimensions.')
        surf[:,:,:3]*=2.**cmd['exposure_ev'];surf[:,:,3]*=cmd['opacity']
        return straight(premul(surf)+premul(x)*(1-surf[:,:,3:4]))
    else:raise ValueError('Unknown filter.')
    rgb[:]=np.clip(rgb,0,64)
    return a
def preview(a,mode):
    need(mode in ('clip','reinhard'),'Bad tone-map preset.')
    rgb=a[:,:,:3]
    rgb=np.clip(rgb,0,1) if mode=='clip' else rgb/(1+rgb)
    srgb=np.where(rgb<=.0031308,12.92*rgb,1.055*np.power(rgb,1/2.4)-.055)
    b=np.concatenate([srgb,a[:,:,3:4]],axis=2)
    return Image.fromarray(np.uint8(np.rint(b*255)),'RGBA')
def proof(im,profile,intent):
    need(integer(intent,0,3),'Invalid ICC proof intent.')
    s=ImageCms.createProfile('sRGB')
    d=s if profile is None else ImageCms.getOpenProfile(io.BytesIO(profile))
    t=ImageCms.buildProofTransformFromOpenProfiles(s,s,d,'RGB','RGB',proofRenderingIntent=intent)
    out=ImageCms.applyTransform(im.convert('RGB'),t).convert('RGBA');out.putalpha(im.getchannel('A'))
    return out
def pack_image(im):
    q=io.BytesIO();im.save(q,format='PNG');return q.getvalue()
def run(ws,d):
    need(shape(d,('source','stack','preview','proof')) and type(d['stack']) is list and 1<=len(d['stack'])<=24,'Bad non-destructive filter stack.')
    raw=pin(ws,d['source'],4*1024*1024);orig,rgba=input_png(raw);cur=orig.copy();h,w,_=cur.shape;receipts=[]
    source_pin=sha(raw)
    for val in d['stack']:
        need(shape(val,('id','enabled','mask','operation')) and type(val['enabled']) is bool and
             type(val['id']) is str and 1<=len(val['id'])<=64 and val['id'] not in {x['id'] for x in receipts},'Bad filter layer.')
        before=cur.copy()
        mask=mask_expr(val['mask'],rgba,w,h) if val['mask'] is not None else bytes([255])*(w*h)
        enabled=np.frombuffer(mask,dtype=np.uint8).reshape(h,w)>0
        if val['enabled']:
            f=operation(cur,val['operation'],ws);need(np.isfinite(f).all(),'Filter generated non-finite HDR values.')
            weights=np.frombuffer(mask,dtype=np.uint8).reshape(h,w,1)/255
            # Do not canonicalize invisible RGB outside the write region.
            out=straight(premul(cur)*(1-weights)+premul(f)*weights);cur[enabled]=out[enabled]
        need(np.array_equal(cur[~enabled],before[~enabled]),'Filter modified a protected sample.')
        receipts.append({'id':val['id'],'enabled':val['enabled'],'protected_pixels':int((~enabled).sum()),
                         'changed_pixels':int(np.any(cur!=before,axis=2).sum()),'linear_peak':float(cur[:,:,:3].max())})
    im=preview(cur,d['preview']); rendered=pack_image(im);outputs={'preview.png':rendered,'source.png':raw,
        'stack.json':encode(d)}
    if d['proof'] is not None:
        x=d['proof'];need(shape(x,('profile','intent')),'Invalid soft proof recipe.')
        pdata=None if x['profile'] is None else pin(ws,x['profile'],524288)
        out=proof(im,pdata,x['intent']);outputs['soft-proof.png']=pack_image(out)
        pr={'intent':x['intent'],'profile':'built-in-srgb' if pdata is None else sha(pdata),'alpha_preserved':out.getchannel('A').tobytes()==im.getchannel('A').tobytes()}
    else:pr=None
    q=io.BytesIO();np.save(q,np.asarray(cur,dtype='<f4'),allow_pickle=False);outputs['linear-rgba-f32.npy']=q.getvalue()
    return {'schema':'mossrail.mosspaint/v1','source_sha256':source_pin,'stack_sha256':sha(encode(d)),
            'dimensions':[w,h],'layers':receipts,'linear_peak':float(cur[:,:,:3].max()),
            'hdr_values_over_one':int((cur[:,:,:3]>1).sum()),'proof':pr,
            'artifact_sha256':{k:sha(v) for k,v in outputs.items()}},outputs
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',required=True);p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:r,outputs=run(w,decode(w.read(a.job,128*1024)[0]))
        if not a.zip:sys.stdout.buffer.write(encode(r));return 0
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
            for k,v in sorted({**outputs,'report.json':encode(r)}.items()):z.writestr(k,v)
        sys.stdout.buffer.write(b.getvalue());return 0
    except (Fault,TypeError,ValueError,OSError,KeyError,ImageCms.PyCMSError) as e:
        p.exit(2,encode(e.data if isinstance(e,Fault) else {'error':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
