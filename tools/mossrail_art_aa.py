"""§159: approved pixel-art AA ramps, explicit manual edit gate."""
import argparse,json
from pathlib import Path
import numpy as np
from mossrail_art_clusters import read
from mossrail_art_grid import need,sha,png,rawzip

def px(v):
    need(type(v) is list and len(v)==4 and all(type(n) is int and 0<=n<=255 for n in v),'invalid RGBA value')
    return tuple(v)
def analyze(im,profile,marked):
    h,w=im.shape[:2]
    need(marked.shape==(h,w),'mask dimensions differ')
    allowed=profile.get('allow_manual',False);levels=profile.get('alpha_levels',[])
    need(type(allowed) is bool and isinstance(levels,list) and len(levels)<=16 and all(type(v) is int and 0<v<255 for v in levels),'invalid AA profile')
    ramps=[]
    for row in profile.get('ramps',[]):
        need(3<=len(row)<=16,'ramp needs endpoints and at least one transition')
        t=[px(v) for v in row];need(len(set(t))==len(t) and all(x[3]==255 for x in t),'invalid opaque ramp')
        ramps.append(t)
    need(len(ramps)<=32,'ramp budget')
    region=profile.get('region',[0,0,w,h]);x,y,X,Y=region
    need(all(type(a) is int for a in region) and 0<=x<x+X<=w and 0<=y<y+Y<=h and X*Y<=131072,'region outside bounds')
    mid_colors={j for t in ramps for j in t[1:-1]}
    tests=[]
    for j in range(y,y+Y):
        for i in range(x,x+X):
            v=tuple(int(k) for k in im[j,i])
            if not (0<v[3]<255 or v in mid_colors):continue
            neighbors={}
            for dy in (-1,0,1):
                for dx in (-1,0,1):
                    if (dx or dy) and 0<=i+dx<w and 0<=j+dy<h:
                        neighbors[(dx,dy)]=tuple(int(u) for u in im[j+dy,i+dx])
            if v[3]<255:
                edge=any(p[3]==0 for p in neighbors.values()) and any(p[3]==255 for p in neighbors.values())
                ramp=v[3] in levels and any(p[:3]==v[:3] and p[3]==255 for p in neighbors.values())
                kind='alpha-transition'
            else:
                candidate=[t for t in ramps if v in t[1:-1]]
                edge=any(p[3] in (0,255) for p in neighbors.values())
                ramp=any(any(p in (t[0],t[-1]) and neighbors.get((-dx,-dy))==(t[-1] if p==t[0] else t[0])
                    for (dx,dy),p in neighbors.items()) for t in candidate)
                edge=edge and ramp;kind='opaque-ramp-transition'
            approved=bool(allowed and marked[j,i] and edge and ramp)
            tests.append({'xy':[i,j],'rgba':list(v),'kind':kind,'approved':approved,
              'reason':'manual-approved' if approved else 'not-on-edge' if not edge else 'outside-ramp' if not ramp else 'not-authorized'})
    return tests

def propose(im,profile,marked,edits):
    out=im.copy(); seen=set();h,w=im.shape[:2]
    need(profile.get('allow_manual',False) and len(edits)<=1024,'manual AA disabled or edit budget exceeded')
    operations=[]
    for r in edits:
        x,y=r['xy'];v=px(r['rgba'])
        need(type(x) is int and type(y) is int and 0<=x<w and 0<=y<h and marked[y,x] and (x,y) not in seen,'unauthorized manual AA coordinate')
        operations.append({'xy':[x,y],'before':im[y,x].tolist(),'after':list(v)});out[y,x]=v;seen.add((x,y))
    checks={tuple(t['xy']):t for t in analyze(out,profile,marked)}
    need(all(k in checks and checks[k]['approved'] for k in seen),'manual edit failed edge or ramp gate')
    return out,operations

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['analyze','propose','apply','undo'])
    p.add_argument('image',type=Path);p.add_argument('job',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    try:
        j=json.loads(a.job.read_text());raw,im=read(a.image); before=sha(im.tobytes())
        need(isinstance(j['asset'],str) and 0<len(j['asset'])<=64,'invalid asset')
        if a.action in ('analyze','propose'):
            need(sha(raw)==j['expect'],'image revision differs')
            profile=j['profile'];mask=j.get('approved')
            marked=np.zeros(im.shape[:2],bool)
            if mask:
                file=Path(mask['path']);need(not file.is_absolute() and '..' not in file.parts,'approval mask must be local')
                src,m=read(a.job.resolve().parent/file)
                need(sha(src)==mask['sha256'] and m.shape==im.shape and np.all(m[:,:,3]==255) and np.all(m[:,:,:3]==m[:,:,0,None]) and np.all((m[:,:,0]==0)|(m[:,:,0]==255)),'invalid approved mask')
                marked=(m[:,:,0]>0)
            out,ops=(im,[]) if a.action=='analyze' else propose(im,profile,marked,j['edits'])
            checked=analyze(out,profile,marked)
            report={'operation':'art.159','asset':j['asset'],'status':a.action,'before_source':sha(raw),
                'before_pixels':before,'after_pixels':sha(out.tobytes()),'approved_mask_sha256':mask['sha256'] if mask else None,
                'classified':checked,'operations':ops}
        else:
            reverse=a.action=='undo'
            need(j['operation']=='art.159' and before==j['after_pixels' if reverse else 'before_pixels'],'patch revision mismatch')
            need(reverse or sha(raw)==j['before_source'],'original source bytes differ')
            out=im.copy();seen=set()
            need(len(j['operations'])<=1024,'patch quota')
            for r in j['operations']:
                x,y=r['xy'];need(type(x) is int and type(y) is int and 0<=y<out.shape[0] and 0<=x<out.shape[1] and (x,y) not in seen,'invalid patch coordinate')
                old,new=px(r['before']),px(r['after'])
                if reverse:old,new=new,old
                need(tuple(out[y,x])==old,'reviewed patch pixels differ')
                out[y,x]=new;seen.add((x,y))
            need(sha(out.tobytes())==j['before_pixels' if reverse else 'after_pixels'],'patch output hash differs')
            report=dict(j,status=a.action)
        files={'report.json':json.dumps(report,indent=2).encode(),'preview.png':png(out)}
        if a.action in ('apply','undo'):files.update({'result.png':png(out),'source.png':raw})
        rawzip(a.output,files)
        print(json.dumps({'status':a.action,'classified':len(report['classified']),'edited':len(report['operations'])}))
    except (ValueError,TypeError,OSError,KeyError) as e:p.exit(2,'Art Antialias: '+str(e)+'\n')
if __name__=='__main__':main()
