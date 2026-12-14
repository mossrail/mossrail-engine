"""Native clip evaluation and skinning composed into a local animation graph."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import tempfile

from mossrail_document import decode,encode,fail

SCHEMA='mossrail.anim3d-flow/v1'
FIELDS={'schema','fps','ticks','clips','segments','layers','events','constraints','root_joint','mesh'}
CHANNELS={'translation':[0,0,0],'rotation':[0,0,0,1],'scale':[1,1,1]}

def need(ok,msg,code='MR_ANIM3D_PLAN'):
    if not ok:
        fail(code,msg)

def numeric(v,b=100_000):
    return type(v) in (int,float) and -b<=v<=b

def integer(v,a,b):
    return type(v) is int and a<=v<=b

def vec(v,n,b=100_000):
    return type(v) is list and len(v)==n and all(numeric(x,b) for x in v)

def weights_at(knots,t):
    if t<=knots[0][0]:
        return knots[0][1]
    for (a,x),(b,y) in zip(knots,knots[1:]):
        if t<=b:
            return (x*(b-t)+y*(t-a))//(b-a)
    return knots[-1][1]

def rest(joints):
    return {j['id']:{k:list(j.get('rest',{}).get(k,v)) for k,v in CHANNELS.items()} for j in joints}

def canonical_plan(doc):
    from mossrail_anim3d_retarget import match
    from mossrail_access_policy import identifier as name
    need(type(doc) is dict and FIELDS<=doc.keys()<=FIELDS|{'motion_profiles','retarget','speech','crowd','ragdoll'} and doc['schema']==SCHEMA and
         integer(doc['fps'],1,120) and integer(doc['ticks'],1,120) and doc['ticks']<=10*doc['fps']+1
         and name(doc['root_joint']),
         'Expected versioned animation graph and valid sample length.')
    clips=doc['clips']
    need(type(clips) is dict and 1<=len(clips)<=8 and all(name(k) and type(v) is str for k,v in clips.items()),
         'Expected one to eight workspace clip references.')
    s=doc['segments'];layers=doc['layers'];events=doc['events'];constraints=doc['constraints']
    need(type(s) is list and 1<=len(s)<=16 and type(layers) is list and len(layers)<=8 and type(events) is list
         and len(events)<=128 and type(constraints) is list and len(constraints)<=8,
         'Animation graph exceeds segment, layer, notify or constraint limits.')
    prev=-1;sections=[]
    for row in s:
        need(type(row) is dict and row.keys()=={'at','clip','blend'} and integer(row['at'],prev+1,doc['ticks']-1)
             and integer(row['blend'],0,doc['ticks']-row['at']),'Invalid segment transition.')
        clip=row['clip']
        if type(clip) is dict:
            need(clip.keys()=={'desired'},'Invalid motion metric request.')
            clip=match(doc.get('motion_profiles',{}),clip['desired'])
        need(type(clip) is str and clip in clips,'Unknown state clip.')
        sections.append({**row,'clip':clip})
        prev=row['at']
    need(sections[0]['at']==0 and sections[0]['blend']==0,'Initial state must start at tick zero without blending.')
    for r in layers:
        need(type(r) is dict and r.keys()=={'clip','weight_ppm','mode','mask'} and type(r['clip']) is str and r['clip'] in clips
             and r['mode'] in ('additive','overlay') and integer(r['weight_ppm'],0,1_000_000)
             and type(r['mask']) is list and len(r['mask'])<=32 and all(map(name,r['mask']))
             and len(r['mask'])==len(set(r['mask'])),'Invalid pose layer.')
    for r in events:
        need(type(r) is dict and r.keys()=={'clip','tick','intent'} and type(r['clip']) is str and r['clip'] in clips
             and integer(r['tick'],0,100000) and name(r['intent']),'Invalid animation notify.')
    for c in constraints:
        need(type(c) is dict and c.get('kind') in ('two-bone','look-at'),'Invalid joint constraint.')
        if c['kind']=='two-bone':
            need(c.keys()=={'kind','root','mid','end','target','pole'} and
                 all(name(c[k]) for k in ('root','mid','end')) and len({c['root'],c['mid'],c['end']})==3
                 and vec(c['target'],3) and vec(c['pole'],3),
                 'Expected a two-bone chain, target and pole.')
        else:
            need(c.keys()=={'kind','joint','target'} and name(c['joint']) and vec(c['target'],3),'Expected look-at target.')
    rt=doc.get('retarget',{})
    need(type(rt) is dict and rt.keys()<=clips.keys(),'Invalid retarget clip mapping.')
    for item in rt.values():
        need(type(item) is dict and item.keys()=={'mapping','scale'} and type(item['mapping']) is dict and
             1<=len(item['mapping'])<=32 and all(name(k) and name(v) for k,v in item['mapping'].items()) and
             numeric(item['scale'],10) and item['scale']>0,'Invalid retarget map or scale.')
    speech=doc.get('speech',[])
    need(type(speech) is list and len(speech)<=128 and all(type(e) is dict and
         e.keys()=={'morph','at','peak','end','weight_ppm'} and name(e['morph']) and
         integer(e['at'],0,doc['ticks']-1) and integer(e['peak'],e['at'],doc['ticks']-1) and
         integer(e['end'],e['peak'],doc['ticks']-1) and integer(e['weight_ppm'],0,1_000_000) for e in speech),
         'Invalid authored phoneme cue envelope.')
    crowd=doc.get('crowd',[])
    need(type(crowd) is list and len(crowd)<=32 and all(type(a) is dict and a.keys()=={'id','phase','origin'} and
         name(a['id']) and integer(a['phase'],0,doc['ticks']-1) and vec(a['origin'],3) for a in crowd)
         and len({a['id'] for a in crowd})==len(crowd),'Invalid crowd frame-instance layout.')
    return sections

def bake(joints,frames,fps):
    return {'version':1,'duration':len(frames)/fps,'loop':False,'joints':joints,
            'tracks':[{'joint':j['id'],**{k:{
                'interpolation':'step','keys':[[i/fps,s['local'][j['id']][k]] for i,s in enumerate(frames)]
            } for k in CHANNELS}} for j in joints]}

def deform(mesh,clip,times,engine,scratch,frames,speech):
    from mossrail_anim3d_native import skin
    need(type(mesh) is dict and mesh.keys()=={'vertices','triangles','morphs'} and type(mesh['vertices']) is list and
         1<=len(mesh['vertices'])<=256 and type(mesh['triangles']) is list and len(mesh['triangles'])<=384
         and type(mesh['morphs']) is list and len(mesh['morphs'])<=4,'Invalid tight mesh/morph scope.')
    for v in mesh['vertices']:
        need(type(v) is dict and v.keys()=={'position','weights'} and vec(v['position'],3) and
             type(v['weights']) is list and 1<=len(v['weights'])<=4,'Invalid skinned vertex.')
    spec={'version':1,'clip':clip,'vertices':mesh['vertices'],'triangles':mesh['triangles']}
    answer=skin(engine,spec,times,scratch)
    original=[row['vertices'] for row in answer['samples']]
    combined=deepcopy(original)
    seen=set()
    for morph in mesh['morphs']:
        from mossrail_access_policy import identifier as name
        need(type(morph) is dict and morph.keys()=={'id','deltas','weights'} and name(morph['id'])
             and morph['id'] not in seen and type(morph['deltas']) is list and
             len(morph['deltas'])==len(spec['vertices']) and all(vec(v,3) for v in morph['deltas']),
             'Invalid morph vertex vector or ID.')
        seen.add(morph['id']);knots=morph['weights']
        need(type(knots) is list and 1<=len(knots)<=64 and all(type(r) is list and len(r)==2 and
             integer(r[0],0,len(frames)-1) and integer(r[1],0,1_000_000) for r in knots)
             and all(a[0]<b[0] for a,b in zip(knots,knots[1:])),'Invalid morph timeline.')
        vertices=[{**v,'position':[x+y for x,y in zip(v['position'],d)]} for v,d in zip(spec['vertices'],morph['deltas'])]
        shifted=skin(engine,{**spec,'vertices':vertices},times,scratch)['samples']
        for i,frame in enumerate(frames):
            weight=weights_at(knots,i)
            for cue in speech:
                if cue['morph']!=morph['id'] or not cue['at']<=i<=cue['end']:
                    continue
                peak=cue['weight_ppm']
                if i==cue['peak']:
                    value=peak
                elif i<cue['peak']:
                    value=peak*(i-cue['at'])//(cue['peak']-cue['at'])
                else:
                    value=peak*(cue['end']-i)//(cue['end']-cue['peak'])
                weight=max(weight,value)
            frame.setdefault('morph_weights',{})[morph['id']]=weight
            for v,row in enumerate(shifted[i]['vertices']):
                for ax,result in enumerate(row):
                    combined[i][v][ax]+=(result-original[i][v][ax])*weight/1_000_000
    need(all(c['morph'] in seen for c in speech),'Phoneme cue refers to an unknown morph.')
    return combined

def run(workspace,engine,plan):
    from mossrail_anim3d_native import sample
    from mossrail_anim3d_blend import blend,layer
    from mossrail_anim3d_ik import solve
    from mossrail_anim3d_retarget import retarget
    from mossrail_anim3d_stream import pack,unpack
    raw,_=workspace.read(plan,128*1024)
    doc=decode(raw);segments=canonical_plan(doc)
    count,fps=doc['ticks'],doc['fps']
    times=[i/fps for i in range(count)]
    clips={}
    for i,p in doc['clips'].items():
        clip=decode(workspace.read(p,512*1024)[0])
        need(type(clip) is dict and type(clip.get('joints')) is list and 1<=len(clip['joints'])<=32,
             'Expected bounded native pose clip with up to 32 joints.')
        clips[i]=clip
    base=clips[segments[0]['clip']]
    world_rig=[(j['id'],j.get('parent')) for j in base['joints']]
    root=doc['root_joint']
    need((root,None) in world_rig,'Root motion needs a declared root joint.')
    exe=Path(engine).absolute()
    frames=[];previous=None;index=0
    ragdoll=None
    if doc.get('ragdoll') is not None:
        from mossrail_anim3d_ragdoll import Ragdoll
        ragdoll=Ragdoll(doc['ragdoll'],base['joints'])
    need(not doc.get('speech') or doc['mesh'] is not None,'Phoneme tracks require a morph mesh.')
    with tempfile.TemporaryDirectory(prefix='mossrail-anim3d-') as tmp:
        scratch=Path(tmp);samples={};rests=rest(base['joints'])
        for key,clip in clips.items():
            receipt=sample(exe,clip,times,scratch)
            bones=[j['id'] for j in receipt['joints']]
            named=[]
            r=doc.get('retarget',{}).get(key)
            need(r is not None or [(j['id'],j.get('parent')) for j in clip['joints']]==world_rig,
                 'Incompatible clip rig; supply a local retarget map.')
            for row in receipt['samples']:
                p=dict(zip(bones,row['local']))
                if r is not None:
                    p=retarget(p,rest(clip['joints']),rests,r['mapping'],r['scale'])
                named.append((p,row['time']))
            samples[key]=named
        for i in range(count):
            if index+1<len(segments) and segments[index+1]['at']==i:
                index+=1
            cur=segments[index];age=i-cur['at']
            source,time=samples[cur['clip']][age]
            p=deepcopy(source)
            amount=1_000_000
            if index and age<cur['blend']:
                old=segments[index-1]
                a=samples[old['clip']][i-old['at']][0]
                amount=(age+1)*1_000_000//cur['blend']
                p=blend(a,p,amount/1_000_000)
            for l in doc['layers']:
                need(all(k in p for k in l['mask']),'Unknown mask joint.')
                p=layer(p,samples[l['clip']][i][0],rests,l['weight_ppm']/1_000_000,l['mask'],l['mode'])
            p,ik=solve(p,base['joints'],doc['constraints']) if doc['constraints'] else (p,[])
            rag_evidence=None
            if ragdoll is not None:
                p,rag_evidence=ragdoll.apply(p,i)
            position=p[root]['translation']
            rm=[0,0,0] if previous is None else [a-b for a,b in zip(position,previous)]
            previous=position[:]
            notices=[n['intent'] for n in doc['events'] if n['clip']==cur['clip'] and n['tick']==round(time*fps)]
            frames.append({'tick':i,'clip':cur['clip'],'blend_ppm':amount,'local':p,'events':notices,
                           'root_motion':rm,'ik':ik,'ragdoll':rag_evidence,'vertices':None})
        baked=bake(base['joints'],frames,fps)
        world=sample(exe,baked,times,scratch)
        for i,f in enumerate(frames):
            f['world']=dict(zip([j['id'] for j in world['joints']],world['samples'][i]['world']))
        if doc['mesh'] is not None:
            vertices=deform(doc['mesh'],baked,times,exe,scratch,frames,doc.get('speech',[]))
            for f,v in zip(frames,vertices):
                f['vertices']=v
    stream=pack(frames)
    need(unpack(stream)==frames,'Lossless stream roundtrip differs.','MR_ANIM3D_STREAM')
    crowd=[{'id':member['id'],'poses':[{'tick':tick,'source_frame':(tick+member['phase'])%count,
            'root_position':[a+b for a,b in zip(member['origin'],
                             frames[(tick+member['phase'])%count]['world'][root][12:15])]}
            for tick in range(count)]} for member in doc.get('crowd',[])]
    return {'schema':'mossrail.anim3d-flow-report/v1','frames':frames,'stream':stream,'crowd':crowd,
            'source_sha256':sha256(raw).hexdigest(),
            'validation':{'native_pose':True,'native_skin':doc['mesh'] is not None,'stream_roundtrip':True}}

def import_samples(workspace,engine,path):
    """Import an externally captured numeric local-joint take to a native clip."""
    from mossrail_anim3d_native import sample
    take=decode(workspace.read(path,512*1024)[0])
    need(type(take) is dict and take.keys()=={'schema','fps','joints','frames'} and
         take['schema']=='mossrail.anim3d-take/v1' and integer(take['fps'],1,120) and
         type(take['joints']) is list and 1<=len(take['joints'])<=32 and
         type(take['frames']) is list and 1<=len(take['frames'])<=120 and len(take['frames'])<=10*take['fps']+1,
         'Invalid motion-capture data envelope.')
    joints=take['joints']
    need(all(type(j) is dict and type(j.get('id')) is str for j in joints),'Invalid captured joint list.')
    ids={j['id'] for j in joints}
    for row in take['frames']:
        need(type(row) is dict and row.keys()==ids and all(type(t) is dict and t.keys()==CHANNELS.keys()
             and all(vec(t[k],len(v)) for k,v in CHANNELS.items()) for t in row.values()),
             'Capture frame must supply exact local TRS for every joint.')
    f=take['fps']
    clip=bake(joints,[{'local':row} for row in take['frames']],f)
    with tempfile.TemporaryDirectory(prefix='mossrail-anim-take-') as tmp:
        sample(Path(engine).absolute(),clip,[0,(len(take['frames'])-1)/f],Path(tmp))
    return clip
