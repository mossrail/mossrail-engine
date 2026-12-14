"""Author and replay a contact-aware body motion through native FK and skin."""
import argparse
import copy
import io
import math
import tempfile
import zipfile
from pathlib import Path

from mossrail_document import Fault, Workspace, decode, encode, sha
from mossrail_studio_art_bible import require, keys, integer
from mossrail_anim3d_blend import IDENTITY, lerp
from mossrail_anim3d_ik import solve
from mossrail_anim3d_ragdoll import Ragdoll
from mossrail_anim3d_native import sample,skin
from mossrail_studio_motion_scores import bilinear,blend_pose,match,transition
from mossrail_studio_motion_audit import review
from mossrail_studio_motion_interact import interact
from mossrail_studio_rig_character import build
from mossrail_studio_rig import view

ROOT=Path(__file__).resolve().parents[1]


def qz(deg):
    a=math.radians(deg)/2
    return [0,0,math.sin(a),math.cos(a)]


def point(v):
    return type(v) is list and len(v)==3 and all(type(k) in (float,int) and -10<=k<=10 for k in v)


def take_asset(joints,samples,fps):
    length=(len(samples)-1)/fps
    parts=[]
    for j in joints:
        name=j['id']
        track={c:{'keys':[[i/fps,s[name][c]] for i,s in enumerate(samples)]}
               for c in ('translation','rotation')}
        parts.append({'joint':name,**track})
    return {'version':1,'duration':length,'loop':False,'joints':joints,'tracks':parts}


def run(w,d,want_frames):
    require(keys(d,('rig','fps','ticks','ground_y','bind_foot','hand','prop','phases','stride',
                    'ragdoll','masses','limits','arc','scene_colliders')) and integer(d['fps'],12,60)
            and integer(d['ticks'],18,48) and point(d['stride']) and type(d['ground_y']) in (float,int),
            'Invalid motion scene.')
    rig=build(d['rig']); by={j['id']:j for j in rig['joints']}
    require(set(by)>={'root','hip-l','knee-l','foot-l','hip-r','knee-r','foot-r',
                      'shoulder-r','elbow-r','hand-r','shoulder-l','elbow-l','hand-l'},'Missing limb chains.')
    require(keys(d['bind_foot'],('left','right')) and all(point(k) for k in d['bind_foot'].values())
            and keys(d['hand'],('rest','anticipation','place','recover')) and all(point(k) for k in d['hand'].values()),
            'The motion job needs explicit feet and hand targets.')
    phases=d['phases']; ticks=d['ticks']; fps=d['fps']
    require(keys(phases,('anticipation','contact','release','recovery_end')) and
            all(integer(phases[k],0,ticks-1) for k in ('anticipation','contact','release','recovery_end')) and
            0<phases['anticipation']<phases['contact']<phases['release']<phases['recovery_end']==ticks-1,
            'Phase ticks must ascend and finish at the final sample.')
    count=phases['contact']
    rest={}
    joints=[]
    for j in rig['joints']:
        n,k=j['id'],j['parent']
        p=j['at'] if k is None else [a-b for a,b in zip(j['at'],by[k]['at'])]
        rest[n]={'translation':p,'rotation':list(IDENTITY),'scale':[1,1,1]}
        joints.append({'id':n,'rest':rest[n],**({'parent':k} if k else {})})
    def fk(vx,vz,t):
        a=copy.deepcopy(rest)
        f=math.sin(t*math.pi/max(1,count))
        a['root']['translation']=[a['root']['translation'][0]+vx*t,a['root']['translation'][1],vz*t]
        a['hip-l']['rotation']=qz(f*(vx*80+vz*25))
        a['hip-r']['rotation']=qz(-f*(vx*80+vz*25))
        a['shoulder-l']['rotation']=qz(15*f*(1+vz))
        return a
    corner={'sw':'idle','se':'side','nw':'forward','ne':'diagonal'}
    values={'idle':(0,0),'side':(.024,0),'forward':(0,.024),'diagonal':(.024,.024)}
    candidates=[{'id':k,'frame':0,'velocity':list(v),'trajectory':[[a*t for a in v] for t in (1,2,4)]}
                for k,v in values.items()]
    vx,vz=d['stride'][0]/count,d['stride'][2]/count
    desired={'velocity':[vx,vz],'trajectory':[[vx*t,vz*t] for t in (1,2,4)]}
    ranking=match(desired,candidates)
    blend_weight=bilinear([0,0,.024,.024],[vx,vz],corner)
    poses=[];unlocked=[];constraints_log=[];hand_track=[]
    rag=Ragdoll(d['ragdoll'],joints);rag_receipt=[]
    lockL=d['bind_foot']['left'];lockR=d['bind_foot']['right']
    switch_start=1;switch_end=7
    q_right=[lockR[0]+d['stride'][0],lockR[1],lockR[2]+d['stride'][2]]
    prop=d['prop']
    grip=[x+y for x,y in zip(prop['position'],prop['socket'])]
    for tick in range(ticks):
        t=transition(tick,count)
        pose=blend_pose({k:fk(*v,tick) for k,v in values.items()},blend_weight)
        # A bounded authored displacement curve is the physical root trajectory;
        # the bank contributes its predicted posture without double motion.
        pose['root']['translation']=[v+b*t['alpha'] for v,b in zip(rest['root']['translation'],d['stride'])]
        # Six ticks of swing use a smooth horizontal transfer with a symmetric
        # lift arc. The supports are captured in world space, not actor-local.
        swing=transition(max(0,tick-switch_start),switch_end-switch_start)['alpha']
        dest=lerp(lockR,q_right,swing)
        dest[1]+=.16*4*swing*(1-swing)
        if tick<phases['anticipation']:
            hand=lerp(d['hand']['rest'],d['hand']['anticipation'],
                      transition(tick,phases['anticipation'])['alpha'])
        elif tick<=count:
            hand=lerp(d['hand']['anticipation'],grip,
                      transition(tick-phases['anticipation'],count-phases['anticipation'])['alpha'])
        elif tick<=phases['release']:
            hand=lerp(grip,d['hand']['place'],transition(tick-count,phases['release']-count)['alpha'])
        else:
            hand=lerp(d['hand']['place'],d['hand']['recover'],
                      transition(tick-phases['release'],ticks-1-phases['release'])['alpha'])
        targets=[('hip-l','knee-l','foot-l',lockL,[0,.42,.65]),
                 ('hip-r','knee-r','foot-r',dest,[0,.42,.65]),
                 ('shoulder-r','elbow-r','hand-r',hand,[1.1,1.5,-.4])]
        unlocked.append(copy.deepcopy(pose))
        pos,proof=solve(pose,joints,[{'kind':'two-bone','root':a,'mid':b,'end':c,'target':p,'pole':q} for a,b,c,p,q in targets])
        if tick>=phases['release']:
            pos,rb=rag.apply(pos,tick-phases['release'])
            rag_receipt.append(rb)
        poses.append(pos)
        hand_track.append(hand)
        constraints_log.append(proof)
    times=[i/fps for i in range(ticks)]
    clip=take_asset(joints,poses,fps)
    with tempfile.TemporaryDirectory(prefix='mossrail-body-motion-') as tmp:
        folder=Path(tmp)
        corrected=sample(w.engine,clip,times,folder)
        raw=sample(w.engine,take_asset(joints,unlocked,fps),times,folder)
        native={mode:[] for mode in ('ik','fk')}
        positions={mode:[] for mode in native}
        ids=[j['id'] for j in corrected['joints']]
        for mode,bank in [('ik',corrected['samples']),('fk',raw['samples'])]:
            for i,r in enumerate(bank):
                world=dict(zip(ids,r['world'],strict=True))
                b={k:[v[12],v[13],v[14]] for k,v in world.items()}
                left={'bone':'foot-l','ground_y':d['ground_y'],'planted':True,'lock':lockL}
                contact=i<=switch_start or i>=switch_end
                right={'bone':'foot-r','ground_y':d['ground_y'],'planted':contact,
                       **({'lock':lockR if i<=switch_start else q_right} if contact else {})}
                native[mode].append({'tick':i,'bones':b,'root':b['root'],'feet':[left,right],
                                     'hands':[{'bone':'hand-r','target':hand_track[i]}]})
                positions[mode].append({'tick':i,'world':world})
        evidence={k:review(v,masses=d['masses'],arcs=[d['arc']],limits=d['limits']) for k,v in native.items()}
        prop_trace=interact(positions['ik'],prop,phases,hand='hand-r',floor_y=d['ground_y'],colliders=d['scene_colliders'],tolerance=.028)
        show={}
        shots=sorted({0,6,count,phases['release'],ticks-1})
        if want_frames:
            result=skin(w.engine,{'version':1,'clip':clip,'vertices':rig['vertices'],'triangles':rig['triangles']},
                        [times[i] for i in shots],folder)
            for i,s in zip(shots,result['samples'],strict=True):
                shot_rig=copy.deepcopy(rig)
                shot_pose=copy.deepcopy(s)
                # Show the real measured held/released prop along the skinned
                # courier, in the same maquette coordinate space.
                prop_at=prop_trace['frames'][i]['position']; e=prop['half_extent']
                def prop_part(name,layer,lo,hi):
                    box={'min':lo,'max':hi}
                    return {'id':name,'layer':layer,'joint':'root','blend':None,'near':[box],'low':[box]}
                pick=prop_part('pickup-object','accessory',[a-b for a,b in zip(prop_at,e)],[a+b for a,b in zip(prop_at,e)])
                scene=[prop_part(c['id'],'body',c['lo'],c['hi']) for c in d['scene_colliders']]
                spectator=build({'joints':d['rig']['joints'],'lod':'near','parts':[pick,*scene]})
                nv=len(shot_pose['vertices']);nt=len(shot_rig['triangles'])
                shot_pose['vertices'].extend(v['position'] for v in spectator['vertices'])
                shot_rig['triangles'].extend([q+nv for q in t] for t in spectator['triangles'])
                for k,q in spectator['parts'].items():
                    shot_rig['parts'][k]={'layer':q['layer'],'triangle_indices':[nt+t for t in q['triangle_indices']]}
                for name,b in view(w,f'motion-{i:02}',shot_rig,shot_pose,folder,23).items():
                    show[f'motion-{i:02}-{name}.png']=b
    return {'schema':'mossrail.studio-motion/v1','fk_vs_ik':evidence,'motion_bank':ranking,'blend_space':blend_weight,
            'ik_constraints':constraints_log,'phase_schedule':phases,'object_interaction':prop_trace,
            'native_pose_sha256':sha(encode(corrected)),'sample_count':len(times),'fps':fps,
            'ragdoll':rag_receipt,'transition':{'start':transition(0,count),'end':transition(count,count)},
            'native_clip':clip,'scope':'technical courtyard pickup replay on native FK and skin, not a shipped gameplay controller'},show


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--job',required=True);p.add_argument('--zip',action='store_true');o=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:
            report,imgs=run(w,decode(w.read(o.job,192*1024)[0]),o.zip)
        if o.zip:
            buffer=io.BytesIO()
            with zipfile.ZipFile(buffer,'w') as z:
                z.writestr(zipfile.ZipInfo('review.json'),encode(report))
                for k,v in sorted(imgs.items()):z.writestr(zipfile.ZipInfo(k),v)
            import sys
            sys.stdout.buffer.write(buffer.getvalue())
        else:print(encode(report).decode(),end='')
    except (Fault,OSError,ValueError) as e:
        p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())


if __name__=='__main__':main()
