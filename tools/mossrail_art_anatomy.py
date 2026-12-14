"""§169: species-specific landmark, bone, angle and proportion validation."""
import argparse,io,json,math
from pathlib import Path
from PIL import Image,ImageDraw
import numpy as np
from mossrail_art_grid import sha,need,rawzip
from mossrail_art_clusters import read
from mossrail_art_palette_registry import name,canonical

def vec(v):
    a=np.asarray(v,float);need(a.shape==(2,) and np.all(np.isfinite(a)) and np.max(np.abs(a))<=1e4,'invalid landmark coordinates');return a
def lim(v,a,b):
    need(type(v) is list and len(v)==2 and all(type(q) in (int,float) and math.isfinite(q) for q in v) and a<=v[0]<=v[1]<=b,'invalid species constraint')
    return v
def verify(profile,request):
    species=name(profile['species']);need(type(profile['version']) is int and profile['version']>=1,'invalid revision')
    need(sha(canonical(profile))==request['profile_revision'],'stale species profile')
    live={};findings=[];amb=[];tags={}
    keys=profile['landmarks'];need(3<=len(keys)<=128 and len(set(keys))==len(keys),'invalid species landmarks')
    for k in keys:name(k)
    occluded=set(request.get('occluded',[]))
    need(occluded<=set(profile.get('occlusion_possible',[])) and occluded<=set(keys),'occlusion not allowed by species/pose')
    q=request['observations'];need(1<=len(q)<=256,'observation budget')
    for r in q:
        k=name(r['id']);v=vec(r['at']);state=r.get('state','observed')
        need(state in ('observed','ambiguous'),'invalid annotation state')
        if k in live:findings.append({'kind':'duplicated','id':k});continue
        live[k]=v;tags[k]=state
        if k not in keys:findings.append({'kind':'unexpected','id':k})
        if state=='ambiguous':amb.append(k)
    for k in keys:
        if k not in live and k not in occluded:findings.append({'kind':'missing','id':k})
    basis=profile['basis'];bones=profile['bones'];bud={}
    for b in bones:
        k=name(b['id']);need(b['a'] in keys and b['b'] in keys and b['a']!=b['b'] and k not in bud,'invalid bone topology')
        bud[k]=b
    need(basis in bud and len(bones)<=128,'invalid scale basis')
    override=request.get('stylization',{})
    for k,v in override.items():
        need(k in profile.get('stylization_allowed',[]) and k in bud and isinstance(v['reason'],str) and len(v['reason'].strip())>=8,'unapproved stylization')
        lim(v['ratio'],.01,20.)
    def present(a):return all(k in live and tags[k]!='ambiguous' for k in a)
    lengths={}
    for k,b in bud.items():
        if present([b['a'],b['b']]):
            length=float(np.linalg.norm(live[b['a']]-live[b['b']]))
            if length<=1e-6:findings.append({'kind':'collapsed_bone','id':k})
            lengths[k]=length
    checked=[]
    if lengths.get(basis,0)>1e-6:
        for k,L in lengths.items():
            standard=lim(bud[k]['ratio'],.001,50.)
            low,high=override[k]['ratio'] if k in override else standard
            ratio=L/lengths[basis];pass_=low<=ratio<=high
            checked.append({'id':k,'ratio_to_basis':ratio,'pass':pass_,'stylized':k in override})
            if not pass_:findings.append({'kind':'proportion','id':k,'ratio':ratio,'allowed':[low,high]})
    else:amb.append(basis)
    angles=[]
    for z in profile.get('angles',[]):
        k=name(z['id']);a,b,c=(z[t] for t in ('a','joint','b'));need(a in keys and b in keys and c in keys and len({a,b,c})==3,'invalid angle topology')
        low,high=lim(z['degrees'],0,180)
        if not present([a,b,c]):continue
        u=live[a]-live[b];v=live[c]-live[b];scale=np.linalg.norm(u)*np.linalg.norm(v)
        if scale<=1e-10:findings.append({'kind':'collapsed_joint','id':k});continue
        degrees=math.degrees(math.acos(float(np.clip(np.dot(u,v)/scale,-1,1))))
        angles.append({'id':k,'degrees':degrees})
        if not low<=degrees<=high:findings.append({'kind':'angle_limit','id':k,'observed_degrees':degrees})
    return {'operation':'art.169','species':species,'version':profile['version'],'status':'review' if findings or amb else 'anatomy-consistent',
       'external_review_recommended':bool(amb),'uncertain_landmarks':sorted(set(amb)),'occluded_marked':sorted(occluded),
       'findings':findings,'bone_measurements':checked,'joint_measurements':angles,'scope':'author-annotated 2D landmarks; no inference of hidden anatomy'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('profile',type=Path);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:
        profile=json.loads(a.profile.read_text());d=json.loads(a.job.read_text());r=verify(profile,d)
        r['asset']=name(d['asset']);size=d.get('preview_size',[96,96]);need(len(size)==2 and all(type(v) is int and 16<=v<=1024 for v in size),'preview budget')
        if 'reference' in d:
            q=d['reference'];root=a.job.resolve().parent;path=(root/q['path']).resolve();need(path.is_relative_to(root),'source must be in job workspace')
            b,im=read(path);need(sha(b)==q['sha256'] and list(im.shape[1::-1])==size,'reference does not align')
            canvas=Image.fromarray(im);r['source_sha256']=sha(b)
        else:canvas=Image.new('RGBA',tuple(size),(19,28,47,255))
        dr=ImageDraw.Draw(canvas)
        lookup={q['id']:q['at'] for q in d['observations']}
        for q in profile['bones']:
            if q['a'] in lookup and q['b'] in lookup:dr.line([tuple(lookup[k]) for k in (q['a'],q['b'])],fill=(115,212,205),width=1)
        for n,v in lookup.items():
            x,y=map(float,v);color=(255,184,82) if n in r['uncertain_landmarks'] else (245,242,246)
            dr.ellipse((x-2,y-2,x+2,y+2),fill=color)
        out=io.BytesIO();canvas.save(out,format='PNG')
        rawzip(a.out,{'report.json':json.dumps(r,indent=2).encode(),'preview.png':out.getvalue()})
        print(json.dumps({'status':r['status'],'findings':len(r['findings'])}))
    except (ValueError,KeyError,TypeError,OSError) as e:p.exit(2,'Art Anatomy: '+str(e)+'\n')
if __name__=='__main__':main()
