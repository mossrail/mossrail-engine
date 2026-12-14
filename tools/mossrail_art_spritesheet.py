"""Art 181: extract pinned spritesheets with explicit cells and timeline."""
import argparse,io,json
from pathlib import Path
import numpy as np
from PIL import Image
from mossrail_art_grid import need,sha,rawzip
from mossrail_art_identity import image
from mossrail_art_palette_registry import name

def pair(v,l,h):
    need(len(v)==2 and all(type(x) is int and l<=x<=h for x in v),'invalid cell geometry')
    return v
def playback(manifest,clip,ms):
    need(type(ms) is int and ms>=0,'invalid playback clock')
    p=manifest['clips'][clip];duration=p['duration_ms']
    t=ms%duration if p['loop'] else min(ms,duration-1)
    for f in p['frames']:
        if t<f['at_ms']+f['duration_ms']:return f
    raise ValueError('timeline has a gap')
def render(im,job):
    h,w=im.shape[:2];cw,ch=pair(job['cell'],1,512);ox,oy=pair(job['origin'],0,8192)
    cols,rows=pair(job['grid'],1,128);gx,gy=pair(job.get('spacing',[0,0]),0,512);p=job.get('padding',0)
    need(cols*rows<=512 and type(p) is int and 0<=2*p<min(cw,ch),'invalid padding or grid quota')
    need(ox+cols*(cw+gx)-gx<=w and oy+rows*(ch+gy)-gy<=h,'sheet grid clipped')
    regions={};used=set()
    for q in job.get('excluded',[]):
        x,y,a,b=q['box'];need(all(type(k) is int for k in q['box']) and 0<=x<x+a<=w and 0<=y<y+b<=h and q['kind'] in ('label','ui','guide'),'invalid exclusion')
        regions[(x,y,a,b)]=q['kind']
    meta={};b={};permit=np.zeros((h,w),bool);alpha=im[:,:,3];boxes={}
    for v in job['frames']:
        k=name(v['id']);i,j=pair(v['cell'],0,127)
        need(i<cols and j<rows and (i,j) not in used and k not in meta,'duplicate or invalid sprite cell')
        used.add((i,j));x=ox+i*(cw+gx);y=oy+j*(ch+gy)
        xx=x+p; yy=y+p; ww=cw-2*p;hh=ch-2*p
        need(not any(xx<a+c and xx+ww>a and yy<bb+e and yy+hh>bb for a,bb,c,e in regions),'label or UI intersects a sprite crop')
        tile=im[yy:yy+hh,xx:xx+ww];s=tile[:,:,3]
        gx0,gy0=pair(v['pivot'],0,512);need(gx0<=ww and gy0<=hh,'pivot outside crop')
        need(s.any() and np.any(s==0),'frame must contain content and transparency')
        if v.get('require_clear_edge',True):
            need(not (s[0,:].any() or s[-1,:].any() or s[:,0].any() or s[:,-1].any()),'sprite cropped or bleeds into edge: '+k)
        permit[yy:yy+hh,xx:xx+ww]=True
        data=io.BytesIO();Image.fromarray(tile).save(data,format='PNG')
        path=f'frames/{k}.png';b[path]=data.getvalue();boxes[k]=(xx,yy,ww,hh)
        meta[k]={'path':path,'sha256':sha(b[path]),'pivot':[gx0,gy0],'source_rect':[xx,yy,ww,hh]}
    need(0<len(meta)==job['expected_count']<=512,'unexpected extraction count')
    for x,y,a,bh in regions:permit[y:y+bh,x:x+a]=True
    need(not np.any((alpha>0)&~permit),'opaque pixels outside sprite crops and approved labels: bleeding, drift or undeclared content')
    clips={};visited=set()
    for q in job['clips']:
        k=name(q['id']);need(k not in clips and type(q['loop']) is bool and 1<=len(q['sequence'])<=512,'invalid clip')
        out=[];t=0
        for f in q['sequence']:
            ref=name(f['frame']);duration=f['ms'];need(ref in meta and type(duration) is int and 1<=duration<=10000,'invalid timing or missing frame')
            events=[]
            for e in f.get('events',[]):
                et=e['ms'];need(type(et) is int and 0<=et<duration,'event outside frame')
                events.append(dict(id=name(e['id']),at_ms=t+et))
            need(len({(e['at_ms'],e['id']) for e in events})==len(events),'duplicated event')
            visited.add(ref);out.append(dict(frame=ref,at_ms=t,duration_ms=duration,events=sorted(events,key=lambda x:(x['at_ms'],x['id']))));t+=duration
        clips[k]=dict(loop=q['loop'],duration_ms=t,frames=out)
    need(visited==set(meta),'unplayed cells')
    manifest={'operation':'art.181','asset':name(job['asset']),'source_revision':job['source']['sha256'],
      'cell':[cw,ch],'origin':[ox,oy],'exclusion_count':len(regions),'frames':meta,'clips':clips}
    for k,q in clips.items():
        need(all(playback(manifest,k,f['at_ms'])==f for f in q['frames']),'timeline boundary failure')
    sheet=np.concatenate([im[y:y+hh,x:x+ww] for x,y,ww,hh in list(boxes.values())[:8]],axis=1)
    buf=io.BytesIO();Image.fromarray(sheet).save(buf,format='PNG')
    b.update({'manifest.json':json.dumps(manifest,indent=2).encode(),'preview.png':buf.getvalue()});return manifest,b

def run(job,out):
    d=json.loads(job.read_text());im=image(job.resolve().parent,d['source']);m,b=render(im,d);rawzip(out,b);return m
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:m=run(a.job,a.out);print(json.dumps({'frames':len(m['frames']),'clips':len(m['clips'])}))
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Spritesheet: '+str(e)+'\n')
