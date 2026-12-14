"""§163: lightness-ordered ramps and selective, gamut-safe hue rotation."""
import argparse,math,json
from pathlib import Path
import numpy as np
from mossrail_art_colorimetry import decode,encode,oklab,from_lab,gamut,clip,relative
from mossrail_art_palette_registry import registry,rgba,canonical,revise,name
from mossrail_art_clusters import read
from mossrail_art_grid import need,png,rawzip,sha

def lab(v):return oklab(decode(np.asarray(v[:3])/255))
def ratio(a,b):
    x,y=sorted([relative(decode(np.asarray(v[:3])/255)) for v in (a,b)])
    return (y+.05)/(x+.05)

def analyze(reg,ramps):
    rows=registry(reg);result={}
    need(1<=len(ramps)<=32,'ramp count budget')
    for r in ramps:
        id=name(r['id']);need(id not in result,'duplicate ramp ID')
        mat=name(r['material']);keys=r['slots']
        need(2<=len(keys)<=32 and len(set(keys))==len(keys) and all(k in rows and rows[k][2] in (mat,'global') for k in keys),'slots do not belong to material')
        cs=[rows[k][0] for k in keys];need(all(v[3]==255 for v in cs),'color ramps require opaque slots')
        L=[lab(a) for a in cs];delta=[float(np.linalg.norm(a-b)) for a,b in zip(L,L[1:])]
        order=r.get('order','ascending')
        need(order in ('ascending','any'),'unknown lightness constraint')
        viol=[i for i,(a,b) in enumerate(zip(L,L[1:])) if b[0]<=a[0]+1e-8 and order=='ascending']
        limit=r.get('redundant_below',.02);need(type(limit) in (int,float) and 0<=limit<=1,'invalid redundancy threshold')
        temperature=[float(_lab[2]) for _lab in L] # warm yellow to cool blue opponent axis
        result[id]={'slots':keys,'material':mat,'order':order,'lightness':[float(x[0]) for x in L],
              'yellow_blue_opponent_axis':temperature,'step_distances_oklab':delta,'out_of_order_steps':viol,
              'redundant_steps':[i for i,d in enumerate(delta) if d<limit],'endpoint_luminance_contrast':ratio(cs[0],cs[-1])}
    return result

def rotate(c,degrees):
    value=lab(c);a,b=value[1:];rad=math.radians(degrees)
    moved=np.array([value[0],a*math.cos(rad)-b*math.sin(rad),a*math.sin(rad)+b*math.cos(rad)])
    rgb=from_lab(moved);compress=not gamut(rgb)
    if compress:
        left,right=0.,1.
        for i in range(26):
            k=(left+right)*.5;q=moved.copy();q[1:]*=k
            if gamut(from_lab(q),0):left=k
            else:right=k
        moved[1:]*=left;rgb=from_lab(moved)
    return (*np.rint(255*encode(clip(rgb))).astype(int).tolist(),c[3]),compress

def remap(p,ramps,edit):
    start=analyze(p,ramps);id=edit['ramp'];row=start[id];slots=set(edit['slots'])
    amount=edit['degrees']; floor=edit.get('min_endpoint_contrast',1.)
    need(slots and slots<=set(row['slots']) and type(amount) in (int,float) and -180<=amount<=180 and 1<=floor<=21,'invalid rotation or contrast constraint')
    import copy
    new=copy.deepcopy(p);new['version']+=1;compressed=[];updates={};protected=[]
    for entry in new['entries']:
        k=entry['id']
        if k not in slots:continue
        if entry['locked']:protected.append(k);continue
        before=rgba(entry['rgba']);after,limit=rotate(before,amount)
        if limit:compressed.append(k)
        entry['rgba']=bytes(after).hex()
        updates[k]={'before':list(before),'after':list(after)}
    after=analyze(new,ramps);now=after[id]
    need(not now['out_of_order_steps'] and now['endpoint_luminance_contrast']>=floor,'remap would violate ramp order or contrast floor')
    revise(p,new,sha(canonical(p)))
    return new,{'analyses_before':start,'analyses_after':after,'updated':updates,'protected_slots':protected,
               'gamut_compressed_slots':compressed,'min_endpoint_contrast':floor}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('registry',type=Path);p.add_argument('job',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--source',type=Path);p.add_argument('--apply',action='store_true');a=p.parse_args()
    try:
        old=json.loads(a.registry.read_text());j=json.loads(a.job.read_text());registry(old)
        need(sha(canonical(old))==j['expect'] and isinstance(j['asset'],str) and 0<len(j['asset'])<=64,'registry pin differs')
        if 'edit' in j:new,r=remap(old,j['ramps'],j['edit'])
        else:new=old;r={'analyses_before':analyze(old,j['ramps']),'updated':{}}
        values=[rgba(e['rgba']) for e in new['entries']]
        swatch=np.repeat(np.repeat(np.array([values],dtype=np.uint8),16,0),16,1)
        files={'preview-swatches.png':png(swatch),'candidate-palette.json':canonical(new)}
        if a.source is not None:
            raw,im=read(a.source);need(sha(raw)==j['source_sha256'],'raster pin differs')
            x,y,w,h=j['region'];need(all(type(v) is int for v in j['region']) and 0<=x<x+w<=im.shape[1] and 0<=y<y+h<=im.shape[0],'invalid remap rectangle')
            oldrows=registry(old);keep={q[0] for q in oldrows.values() if q[4]}
            selected={tuple(v['before']):v['after'] for v in r['updated'].values() if tuple(v['before']) not in keep}
            need(len(selected)==len(r['updated']) or not selected,'ambiguous shared or locked color in raster mapping')
            out=im.copy();b=out[y:y+h,x:x+w];c=im[y:y+h,x:x+w]
            for initial,dest in selected.items():b[np.all(c==initial,axis=2)]=dest
            r['changed_raster_pixels']=int(np.any(out!=im,2).sum());r['source_sha256']=sha(raw)
            files['preview-raster.png']=png(out)
            if a.apply:files.update({'original-raster.png':raw,'result.png':png(out)})
        if a.apply:files.update({'previous-palette.json':canonical(old),'palette.json':canonical(new)})
        r.update(operation='art.163',asset=j['asset'],before=sha(canonical(old)),after=sha(canonical(new)),status='applied' if a.apply else 'candidate')
        files['report.json']=canonical(r);rawzip(a.output,files);print(json.dumps({'status':r['status'],'updated':len(r['updated'])}))
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Ramps: '+str(e)+'\n')
if __name__=='__main__':main()
