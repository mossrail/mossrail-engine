"""Art 184: capture an actual engine run and compare pinned contextual regions."""
import argparse,io,json,subprocess,tempfile
from pathlib import Path
import numpy as np
from PIL import Image
from mossrail_art_grid import need,rawzip,sha
from mossrail_art_identity import image
from mossrail_art_palette_registry import name

def path(root,q):
    p=(root/q['path']).resolve()
    need(p.is_relative_to(root) and p.is_file() and p.stat().st_size<=8_000_000 and sha(p.read_bytes())==q['sha256'],'missing, unsafe or stale runtime input')
    return p
def capture(engine,project,inputs,case,out):
    f=case['tick'];s=case['scale'];l=case['lighting']
    need(type(f) is int and 0<=f<=2000 and type(s) is int and 1<=s<=3 and l in ('scene','neutral'),'capture parameters')
    subprocess.run([str(engine),'--project',str(project),'--input',str(inputs),'--frames',str(f+1),'--out',str(out),'--capture','1',
        '--scale',str(s),'--visual-frame',str(f),'--neutral-lighting',str(int(l=='neutral'))],capture_output=True,check=True,timeout=20)
    return (out/'screenshot.png').read_bytes(),json.loads((out/'visual.json').read_text())

def run(root,engine,d,out):
    project=path(root,d['project']);inputs=path(root,d['inputs']);need(1<=len(d['cases'])<=12,'capture quota')
    files={};results={};seen=set()
    with tempfile.TemporaryDirectory() as tmp:
        for c in d['cases']:
            k=name(c['id']);need(k not in seen,'duplicate capture ID');seen.add(k)
            png,visual=capture(engine,project,inputs,c,Path(tmp)/k)
            with Image.open(io.BytesIO(png)) as bmp:im=np.asarray(bmp.convert('RGBA'))
            ref=image(root,c['reference']);need(ref.shape==im.shape,'reference/render resolution mismatch; no resampling allowed')
            h,w=im.shape[:2];diff=np.any(im!=ref,axis=2);allowed=np.zeros((h,w),bool);findings=[]
            s=c['scale'];need(w%s==0 and h%s==0,'capture is not on scale grid')
            entities={name(x['id']):x for x in visual['entities']}
            for q in c.get('justifications',[]):
                x,y,a,b=q['rect'];need(all(type(v) is int for v in q['rect']) and 0<=x<x+a<=w and 0<=y<y+b<=h and len(q['reason'].strip())>=12,'invalid scoped justification')
                need(q['entity'] in entities or q['entity']=='environment','unknown justification entity')
                if q['entity']!='environment':
                    l,t,r,bottom=entities[q['entity']]['topmost_rect']
                    need(l*s<=x<x+a<=r*s and t*s<=y<y+b<=bottom*s,'justification outside entity pixels')
                allowed[y:y+b,x:x+a]=True
                findings.append({'entity':q['entity'],'rect':q['rect'],'reason':q['reason'],'changed':int(diff[y:y+b,x:x+a].sum())})
            ys,xs=np.where(diff&~allowed)
            focus=[]
            for eid in c['entities']:
                l,t,r,b=entities[eid]['topmost_rect'];l,t,r,b=max(0,l*s),max(0,t*s),min(w,r*s),min(h,b*s)
                focus.append({'id':eid,'screen_rect':[l,t,r,b],'changed_pixels':int(diff[t:b,l:r].sum())})
            results[k]={'state':c['tick'],'lighting':c['lighting'],'scale':s,'camera':visual['camera_offset'],
              'reference_sha256':c['reference']['sha256'],'reference_label':c['reference']['label'],
              'capture_sha256':sha(png),'total_changed_pixels':int(diff.sum()),'unjustified_pixels':len(xs),
              'unjustified_bbox':None if not len(xs) else [int(xs.min()),int(ys.min()),int(xs.max())+1,int(ys.max())+1],
              'assets':focus,'justifications':findings}
            files[f'captures/{k}.png']=png
            heat=np.zeros((h,w,4),np.uint8);heat[diff&allowed]=[253,186,65,255];heat[diff&~allowed]=[251,42,118,255]
            b=io.BytesIO();Image.fromarray(heat).save(b,format='PNG');files[f'diffs/{k}.png']=b.getvalue()
    r={'operation':'art.184','cases':results,'engine_sha256':sha(engine.read_bytes()),'project_sha256':d['project']['sha256'],'input_sha256':d['inputs']['sha256']}
    files['report.json']=json.dumps(r,indent=2).encode();rawzip(out,files);return r

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('engine',type=Path);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:r=run(a.root.resolve(),a.engine.resolve(),json.loads(a.job.read_text()),a.out);print(json.dumps({'cases':len(r['cases'])}))
    except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError) as e:p.exit(2,'Art Context Review: '+str(e)+'\n')
