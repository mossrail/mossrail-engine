"""MossMotion: authorable curves, NLA and bounded motion-capture processing."""
import argparse
import json
import math
import re
from pathlib import Path
from mossrail_anim3d_blend import slerp, blend
from mossrail_anim3d_retarget import retarget
from mossrail_anim3d_stream import pack
from mossrail_creative_rig3d import axisq, check, fk, qmul, qrot, skin, vec, norm, sub, IDENTITY

def capture(text):
    tokens=iter(re.findall(r'[{}]|[^\s{}]+',text))
    def pop():
        return next(tokens,'')
    def need(k):
        check(pop()==k,'invalid BVH; expected '+k)
    def numbers(n):
        return vec([float(pop()) for _ in range(n)],n)
    need('HIERARCHY');need('ROOT')
    bones=[]; channels=[]
    def joint(parent,depth):
        check(depth<=32 and len(bones)<96,'BVH hierarchy exceeds budget')
        k=pop();check(bool(re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.-]*',k)),'invalid BVH joint')
        need('{');need('OFFSET');offset=numbers(3)
        need('CHANNELS');n=int(pop());check(0<=n<=6,'invalid BVH channel count')
        c=[pop() for _ in range(n)]
        check(len(set(c))==n and all(s in {a+b for a in 'XYZ' for b in ('position','rotation')} for s in c),'invalid BVH channel')
        bones.append({'id':k,'parent':parent,'offset':offset});channels.append(c)
        while True:
            t=pop()
            if t=='}':break
            if t=='JOINT':joint(k,depth+1)
            elif t=='End':
                need('Site');need('{');need('OFFSET');end=numbers(3);need('}')
                check(len(bones)<96,'BVH end sites exceed budget')
                bones.append({'id':k+'.end','parent':k,'offset':end});channels.append([])
            else:raise ValueError('invalid BVH hierarchy')
    joint(None,0);need('MOTION');need('Frames:');count=int(pop());need('Frame');need('Time:');dt=float(pop())
    check(2<=count<=1200 and 0<dt<=1,'invalid BVH frame span');fk(bones,{})
    curves={b['id']:{'translation':[],'rotation':[]} for b in bones}
    for i in range(count):
        for bone,c in zip(bones,channels):
            position=list(bone['offset']);rotation=IDENTITY
            for channel,v in zip(c,numbers(len(c))):
                axis='XYZ'.index(channel[0])
                if channel.endswith('position'):position[axis]+=v
                else:rotation=qmul(rotation,axisq([int(k==axis) for k in range(3)],math.radians(v)))
            curves[bone['id']]['translation'].append([i*dt,position])
            curves[bone['id']]['rotation'].append([i*dt,rotation])
    check(not pop(),'trailing BVH motion data')
    return {'bones':bones,'duration':dt*(count-1),'curves':curves}

def curve(keys,t,rotation=False):
    if t<=keys[0][0]:return keys[0][1]
    for a,b in zip(keys,keys[1:]):
        if t>b[0]:continue
        u=(t-a[0])/(b[0]-a[0])
        if rotation:return slerp(a[1],b[1],u)
        if len(a)==3 and len(b)==3:
            return [(1-u)**3*x+3*(1-u)**2*u*p+3*(1-u)*u*u*q+u**3*y for x,p,q,y in zip(a[1],a[2][1],b[2][0],b[1])]
        return [x+(y-x)*u for x,y in zip(a[1],b[1])]
    return keys[-1][1]

def rest(bones):
    return {b['id']:{'translation':b['offset'],'rotation':IDENTITY,'scale':[1,1,1]} for b in bones}

def edit(d):
    bones=d['bones']; target=rest(bones); fk(bones,{})
    dt=vec([d['dt']],1)[0];count=d['frames'];root=d['root']
    check(0<dt<=1 and type(count) is int and 2<=count<=1200 and root in target and
          any(b['id']==root and b.get('parent') is None for b in bones),'invalid timeline')
    clips=d['clips'];check(1<=len(clips)<=16,'invalid clip count')
    dope=[];graph=[]
    for cid,c in clips.items():
        duration=vec([c['duration']],1)[0];check(duration>0,'empty clip')
        source=rest(c.get('bones',bones));fk(c.get('bones',bones),{})
        check(c['curves'].keys()<=source.keys(),'curve bone missing')
        for joint,props in c['curves'].items():
            for prop,keys in props.items():
                check(prop in ('translation','rotation') and 1<=len(keys)<=1200,'invalid channel')
                last=-1
                for key in keys:
                    check(isinstance(key,list) and len(key) in (2,3),'invalid key')
                    t=vec([key[0]],1)[0];check(0<=t<=duration and t>last,'invalid key order')
                    vec(key[1],4 if prop=='rotation' else 3)
                    if prop=='rotation':check(norm(key[1])>1e-12 and len(key)==2,'invalid quaternion')
                    if len(key)==3:check(len(key[2])==2,'invalid handles');[vec(h,3) for h in key[2]]
                    last=t;dope.append([cid,joint,prop,t])
                graph.append({'clip':cid,'bone':joint,'channel':prop,'keys':keys})
        for e in c.get('events',[]):
            check(0<=vec([e[0]],1)[0]<=duration and isinstance(e[1],str),'invalid event')
    strips=d['strips'];check(1<=len(strips)<=24,'invalid NLA strip count')
    frames=[]
    for i in range(count):
        t=i*dt; pose=target; events=[]
        for strip in strips:
            start,end,speed,w=vec([strip['start'],strip['end'],strip.get('speed',1),strip.get('weight',1)],4)
            fade=vec([strip.get('fade',0)],1)[0]
            check(start<end and speed>0 and 0<=fade<=(end-start)/2 and 0<=w<=1,'invalid NLA strip')
            if not start<=t<=end+1e-10:continue
            c=clips[strip['clip']]; dur=c['duration'];elapsed=max(0,(t-start)*speed)
            repeat=strip.get('loop',False)
            n=int(elapsed/dur) if repeat else 0
            u=elapsed-n*dur if repeat else min(elapsed,dur)
            sr=rest(c.get('bones',bones)); local={k:dict(v) for k,v in sr.items()}
            for k,props in c['curves'].items():
                for prop,keys in props.items():
                    v=curve(keys,u,prop=='rotation')
                    if repeat and n and k==c.get('root',root) and prop=='translation':
                        v=[x+n*(z-y) for x,z,y in zip(v,keys[-1][1],keys[0][1])]
                    local[k][prop]=v
            if 'map' in c:local=retarget(local,sr,target,c['map'],c.get('scale',1))
            alpha=w if not fade else w*max(0,min(1,(t-start)/fade,(end-t)/fade))
            pose=blend(pose,local,alpha)
            for at,intent in c.get('events',[]):
                # Events at a loop boundary belong to their own authored markers.
                for cycle in ({max(0,n-1),n} if repeat else {0}):
                    event_time=start+(at+cycle*dur)/speed
                    if event_time<=end and (i-1)*dt+1e-10<event_time<=t+1e-10:
                        events.append([strip['clip'],intent,cycle])
        dynamic=[dict(b,offset=pose[b['id']]['translation']) for b in bones]
        rotations={k:v['rotation'] for k,v in pose.items()}
        world=fk(dynamic,rotations)
        root_now=pose[root]['translation']
        frame={'time':t,'local':pose,'world':world,'root':root_now,'delta':sub(root_now,frames[-1]['root']) if frames else [0,0,0],
               'events':sorted(events)}
        if d.get('mesh'):
            m=d['mesh'];positions=[list(v) for v in m['vertices']]
            frame['drivers']={}
            for driver in m.get('drivers',[]):
                channel=driver['axis'];check(type(channel) is int and 0<=channel<3,'invalid driver axis')
                v=pose[driver['bone']]['translation'][channel]-target[driver['bone']]['translation'][channel]
                w=curve(driver['keys'],v)[0];check(0<=w<=1,'invalid driver weight')
                ds=driver['deltas'];check(len(ds)==len(positions),'morph vertex mismatch')
                positions=[[x+w*y for x,y in zip(a,vec(b,3))] for a,b in zip(positions,ds)]
                frame['drivers'][driver['id']]=w
            # Inverse bind from the fixed skeleton; translation from current playback.
            bindings=fk(bones,{})
            moved=[]
            for v,row in zip(positions,m['weights']):
                check(row and row.keys()<=world.keys() and all(type(w) in (int,float) and 0<w<=1 for w in row.values()),'invalid morph skin weights')
                total=sum(row.values());terms=[]
                for k,w in row.items():
                    a,b=bindings[k];p,q=world[k]
                    from mossrail_anim3d_blend import qinv
                    scaled=qrot(q,qrot(qinv(b),sub(v,a)))
                    terms.append([(x+y)*w/total for x,y in zip(p,scaled)])
                moved.append(list(map(sum,zip(*terms))))
            check(len(moved)==len(positions)==len(m['weights'])<=512,'invalid motion mesh')
            frame['vertices']=moved
        frames.append(frame)
    return {'dope_sheet':dope,'graph':graph,'strips':strips,'stream':pack(frames,16)}

def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('verb',choices=['capture','evaluate'])
    a.add_argument('input',type=Path);a.add_argument('output',type=Path);n=a.parse_args()
    try:
        check(n.input.stat().st_size<=8*1024*1024,'input too large')
        src=n.input.read_text();result=capture(src) if n.verb=='capture' else edit(json.loads(src))
        payload=json.dumps(result,allow_nan=False,separators=(',',':'))
        with n.output.open('x') as f:f.write(payload+'\n')
    except (ValueError,KeyError,TypeError,OSError) as e:a.exit(2,'MossMotion: '+str(e)+'\n')
if __name__=='__main__':main()
