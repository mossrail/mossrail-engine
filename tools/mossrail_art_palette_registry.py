"""§162: versioned global palette, semantic locks and bounded exceptions."""
import argparse,json,math,re
from pathlib import Path
from collections import Counter
import numpy as np
from mossrail_art_clusters import read
from mossrail_art_grid import need,png,rawzip,sha
from mossrail_art_colorimetry import decode,oklab
COLOR=re.compile(r'[0-9a-fA-F]{8}\Z')
NAME=re.compile(r'[a-z][a-z0-9_-]{0,47}\Z')
def canonical(o):return json.dumps(o,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def rgba(s):
    need(isinstance(s,str) and COLOR.fullmatch(s),'expected RRGGBBAA')
    return tuple(bytes.fromhex(s))
def name(x):need(isinstance(x,str) and NAME.fullmatch(x),'invalid stable ID');return x
def registry(p):
    name(p['id'])
    need(type(p['version']) is int and p['version']>=1,'invalid registry version')
    a=p['entries'];need(isinstance(a,list) and 1<=len(a)<=256,'palette entry limit')
    ids={}
    for row in a:
        key=name(row['id']);need(key not in ids,'duplicate slot ID')
        name(row['role']);name(row['material']);r=rgba(row['rgba'])
        weight=row.get('weight',1.)
        need(type(weight) in (int,float) and 0<weight<=8 and type(row['locked']) is bool,'invalid palette weight or lock')
        ids[key]=(r,row['role'],row['material'],float(weight),row['locked'])
    return ids
def revise(prior,current,expect):
    last=registry(prior);new=registry(current)
    need(sha(canonical(prior))==expect and prior['id']==current['id'] and current['version']==prior['version']+1,'stale or invalid registry transition')
    for key,row in last.items():
        if row[4]:need(new.get(key)==row,'locked semantic slot changed: '+key)
    return current

def adjust(image,p,job):
    slots=registry(p);h,w=image.shape[:2]
    need(w*h<=262144,'palette analysis pixel budget exceeded')
    material=name(job['material']);allowed={k:v for k,v in slots.items() if v[2] in ('global',material)}
    need(allowed,'no entries for material')
    x,y,rw,rh=job.get('region',[0,0,w,h])
    need(all(type(v) is int for v in (x,y,rw,rh)) and 0<=x<x+rw<=w and 0<=y<y+rh<=h,'invalid palette analysis region')
    names=set(allowed);lab={k:oklab(decode(np.asarray(v[0][:3])/255)) for k,v in allowed.items()}
    permitted={r[0] for r in allowed.values()};locked={r[0] for r in slots.values() if r[4]}
    region=image[y:y+rh,x:x+rw];out=image.copy();sample=out[y:y+rh,x:x+rw]
    image_values,inverse=np.unique(region.reshape(-1,4),axis=0,return_inverse=True)
    need(len(image_values)<=8192 and len(image_values)*rw*rh<=32000000,'palette analysis unique-color budget exceeded')
    inv=inverse.reshape(rh,rw);exceptions=np.zeros((rh,rw),bool);special={}
    for e in job.get('exceptions',[]):
        px,py,sw,sh=e['region'];v=rgba(e['rgba']);reason=e['reason']
        need(all(type(q) is int for q in (px,py,sw,sh)) and x<=px<px+sw<=x+rw and y<=py<py+sh<=y+rh and isinstance(reason,str) and 4<=len(reason)<=300,'exception requires scope and reason')
        sl=np.s_[py-y:py-y+sh,px-x:px-x+sw];exceptions[sl]|=np.all(region[sl]==v,axis=2)
    for a in job.get('semantic_regions',[]):
        px,py,sw,sh=a['region'];slot=a['slot'];source=rgba(a['source'])
        need(all(type(q) is int for q in (px,py,sw,sh)) and x<=px<px+sw<=x+rw and y<=py<py+sh<=y+rh and slot in names,'invalid semantic assignment')
        dest=slots[slot][0];need(dest[3]==source[3],'semantic assignment must preserve alpha')
        special.setdefault(source,[]).append((px-x,py-y,sw,sh,dest,slot))
    outside=[];blocked=Counter();fixed=0;semantic_edits=0
    for t,row in enumerate(image_values):
        v=tuple(map(int,row));which=inv==t
        if v not in permitted:
            outside.append({'rgba':bytes(v).hex(),'pixels':int(which.sum()),'excepted':int(np.sum(which&exceptions))})
        if v in locked:
            fixed+=int(which.sum());continue
        editable=which&~exceptions
        for i,j,k,l,dest,slot in special.get(v,[]):
            s=np.s_[j:j+l,i:i+k]
            hit=editable[s]
            sample[s][hit]=dest
            semantic_edits+=int(hit.sum());editable[s]=False
        if v in permitted or not editable.any():continue
        choices=[k for k,r in allowed.items() if r[0][3]==v[3]]
        if not choices:blocked['unmatched_alpha']+=int(editable.sum());continue
        candidate=oklab(decode(np.asarray(v[:3])/255))
        dst=min(choices,key=lambda k:(float(np.dot(lab[k]-candidate,lab[k]-candidate))/allowed[k][3],k))
        sample[editable]=allowed[dst][0]
    need(np.array_equal(out[:,:,3],image[:,:,3]),'palette alpha coverage changed')
    return out,{'status':'review' if blocked else 'candidate','version':p['version'],'registry_sha256':sha(canonical(p)),
         'palette_id':p['id'],'material':material,'region':[x,y,rw,rh],'real_rgba_count':len(image_values),'outside_palette':outside,
         'locked_pixels_unchanged':fixed,'semantic_edits':semantic_edits,'violations':dict(blocked),
         'changed_pixels':int(np.any(out!=image,2).sum())}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['audit','quantize','revise'])
    p.add_argument('registry',type=Path);p.add_argument('job',type=Path);p.add_argument('out',type=Path)
    p.add_argument('--source',type=Path);a=p.parse_args()
    try:
        r=json.loads(a.registry.read_text());j=json.loads(a.job.read_text());registry(r)
        if a.action=='revise':
            n=revise(r,j['next'],j['expect']);rawzip(a.out,{'registry.json':canonical(n),'previous.json':canonical(r)})
            print(json.dumps({'version':n['version'],'sha256':sha(canonical(n))}))
            return
        need(a.source is not None,'source is required');raw,im=read(a.source)
        need(sha(raw)==j['expect'] and sha(canonical(r))==j['registry_expect'],'image or palette pin differs')
        result,info=adjust(im,r,j)
        info.update(operation='art.162',asset=name(j['asset']),source_sha256=sha(raw),mode=a.action)
        out=png(result);info['candidate_sha256']=sha(out)
        files={'report.json':canonical(info),'preview.png':out}
        if a.action=='quantize' and not info['violations']:files.update({'result.png':out,'source.png':raw,'registry.json':canonical(r)})
        rawzip(a.out,files);print(json.dumps(info))
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Palette Registry: '+str(e)+'\n')
if __name__=='__main__':main()
