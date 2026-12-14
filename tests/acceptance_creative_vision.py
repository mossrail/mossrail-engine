import argparse,json,shutil,subprocess,sys,tempfile
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
v=[[0,0,0],[1,0,0],[0,1,0],[0,0,1]]
faces=[[0,2,1],[0,1,3],[0,3,2],[1,2,3]]
uv=[[[0,0],[.4,0],[0,.4]],[[.5,0],[.9,0],[.5,.4]],[[0,.5],[.4,.5],[0,.9]],[[.5,.5],[.9,.5],[.5,.9]]]
geometry={'before':{'vertices':v,'triangles':faces,'uv':uv},'candidate':{'vertices':v,'triangles':[[0,1,2],*faces[1:]],
            'uv':[uv[0],uv[0],*uv[2:]]}}
keys=[{'hip':[0,1,0],'foot':[0,0,0]} for _ in range(5)]
other=[{'hip':[0,1,0],'foot':[i*.035,-.02,0]} for i in range(5)]
poses={'before':keys,'candidate':other,'parent':{'foot':'hip'},'dt':1/60,'contact':[{'bone':'foot','ticks':[0,4],'surface_axis':1,'plane':0}]}
with tempfile.TemporaryDirectory() as t:
    tmp=Path(t);assets=ROOT/'fixtures/studio-grade/local-review'
    for k in ('before','proposal','protected','mask'):shutil.copyfile(assets/(k+'.png'),tmp/(k+'.png'))
    shutil.copyfile(ROOT/'demos/portable/ronda-neon-gerador/art/game/rua.png',tmp/'context.png')
    before=np.array(Image.open(tmp/'before.png').convert('RGBA'));candidate=np.array(Image.open(tmp/'proposal.png').convert('RGBA'))
    guard=np.asarray(Image.open(tmp/'protected.png').convert('L'))>0;y,x=np.argwhere(guard)[0]
    candidate[y,x]=[255,0,255,80];candidate[0,0]=[255,0,255,0];Image.fromarray(candidate).save(tmp/'candidate.png')
    job={'before':'before.png','candidate':'candidate.png','protect':'protected.png','mask':'mask.png','context':'context.png',
         'geometry':geometry,'poses':poses}
    def cli(name,s,fail=False):
        i=tmp/(name+'.json');i.write_text(json.dumps(s));o=tmp/name
        cp=subprocess.run([sys.executable,str(ROOT/'tools/mossrail_creative_vision.py'),str(i),str(o)],capture_output=True,text=True)
        if fail:assert cp.returncode==2 and 'review chain' in cp.stderr;return
        assert cp.returncode==0,cp.stderr
        return o,json.loads((o/'report.json').read_text())
    o,r=cli('first',job)
    answer=np.asarray(Image.open(o/'repair.png'))
    permit=(np.asarray(Image.open(tmp/'mask.png').convert('L'))>0)&~guard
    assert np.array_equal(answer[~permit],before[~permit]) and np.array_equal(answer[permit],candidate[permit])
    assert r['proposal_protected_changes']>=1 and r['proposal']['alpha_changed']==2 and r['repair']['alpha_changed']==0
    assert r['repair']['changed']==48 and r['proposal']['silhouette_iou']<1 and r['repair']['silhouette_iou']==1
    assert r['geometry']['before']['orientation_conflicts']==0 and r['geometry']['candidate']['orientation_conflicts']==3
    assert len(r['geometry']['candidate']['illegal_overlaps'])==1
    c=r['poses']['contacts'][0];assert c['before']['slip']==0 and abs(c['candidate']['slip']-.14)<1e-12 and c['candidate']['penetration']==.02
    assert Image.open(o/'context.png').size==(384*3,240)
    job.update(before='first/repair.png',history=r['history']);_,re=cli('second',job)
    assert re['history'][1]['parent']==r['history'][0]['hash']
    job['history'][0]['proposal']='tampered';cli('invalid',job,True)
    result={'section':144,'protected_changes_retained_zero':True,'unaltered_pixels':int((~permit).sum()),
            'changed_pixels':r['repair']['changed'],'winding_conflicts':3,'uv_overlaps':1,'detected_contact_slip':.14,
            'history_tamper_refused':True,'context_pixels':384*3*240}
a.evidence.write_text(json.dumps(result,indent=2)+'\n');print(result)
