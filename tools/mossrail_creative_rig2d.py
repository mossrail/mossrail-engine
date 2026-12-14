"""Rig authoring and side-by-side FK/IK audit through Mossrail native runtime."""
import argparse,io,math,subprocess,sys,tempfile,zipfile
from copy import deepcopy
from pathlib import Path
from PIL import Image
from mossrail_document import Workspace,Fault,decode,encode,sha

ROOT=Path(__file__).resolve().parents[1]
def need(v,m):
    if not v:raise ValueError(m)
def keys(x,k):return type(x) is dict and x.keys()==set(k)
def num(v,a,b):return type(v) in (int,float) and math.isfinite(v) and a<=v<=b
def point(v):return type(v) is list and len(v)==2 and all(num(x,-2048,2048) for x in v)
def pin(ws,d,cap):
    need(keys(d,('path','sha256')),'Expected pinned rig/project input.')
    raw=ws.read(d['path'],cap)[0];need(sha(raw)==d['sha256'],'Input SHA mismatch.')
    return raw
def audit(r):
    bones=r['bones'];parts=r['parts'];assets=r['assets'];seen=set();rig_parts={}
    for b in bones:
        need(point(b['offset']) and b['id'] not in seen and (not b.get('parent') or b['parent'] in seen),'Invalid pivot hierarchy.')
        seen.add(b['id'])
    meshes=0;weights=[]
    for p in parts:
        need(p['bone'] in seen and p['asset'] in assets and point(p['offset']) and p['id'] not in rig_parts,'Invalid sprite separation or pivot.')
        rig_parts[p['id']]=p
        if m:=p.get('mesh'):
            need(len(m['triangles'])>=1,'Mesh lacks triangles.')
            for x in m['vertices']:
                v=x['weights']
                need(point(x['uv']) and v and set(v)<=seen and abs(sum(v.values())-1)<1e-5 and all(num(z,0,1) for z in v.values()),
                     'Mesh weights do not sum to 1 or bind an unknown bone.')
                weights.append(len(v))
            meshes+=1
    need(meshes>0 and max(weights)>1,'Rig lacks a weighted deformable mesh.')
    return {'bones':len(bones),'separate_sprite_parts':len(parts),'deformable_meshes':meshes,
            'weighted_vertices':len(weights),'max_weights_per_vertex':max(weights)},rig_parts
def exec_sample(engine,root,name,rig,job,palette,preview):
    plan=root/(name+'.profile.json');plan.write_bytes(encode(job))
    args=[str(engine),'animation-2d','sample',str(plan),'--rig',str(rig)]
    out=root/(name+'-preview')
    if preview:args+=['--palette',str(palette),'--out',str(out)]
    q=subprocess.run(args,cwd=root,stdin=subprocess.DEVNULL,capture_output=True,timeout=15,check=False)
    need(q.returncode==0,q.stderr.decode(errors='replace')[:500])
    return decode(q.stdout),out
def image_bytes(im):
    b=io.BytesIO();im.save(b,format='PNG');return b.getvalue()
def run(ws,d):
    need(keys(d,('rig','palette','parts','poses','origins','chain','foot_target','constraints','previews'))
         and type(d['origins']) is list and 8<=len(d['origins'])<=24 and all(point(x) for x in d['origins'])
         and type(d['chain']) is list and len(d['chain'])==3 and point(d['foot_target']),'Invalid 2D rig job.')
    rig=decode(pin(ws,d['rig'],384*1024));palette=pin(ws,d['palette'],384*1024)
    srcparts=d['parts'];hits,owned=audit(rig)
    need(type(srcparts) is dict and set(srcparts)==set(rig['assets']),'Every rig sprite part needs a pinned asset.')
    needed={b['id'] for b in rig['bones']}; need(set(d['chain'])<=needed,'Foot chain references unknown bones.')
    expr=d['poses'];need(type(expr) is list and 2<=len(expr)<=8,'Expected pose expression transitions.')
    prev=-1;bone_name='wing'
    source_assets={name:pin(ws,row,384*1024) for name,row in srcparts.items()}
    sprites=decode(source_assets[owned[bone_name]['asset']])
    art_frames={f['id'] for f in sprites['frames']}
    constraints=d['constraints'];need(keys(constraints,('wing_degrees','foot_error_px','limb_delta_px','vertex_step_px'))
          and point(constraints['wing_degrees']) and constraints['wing_degrees'][0]<constraints['wing_degrees'][1]
          and all(num(constraints[k],.0000001,80) for k in ('foot_error_px','limb_delta_px','vertex_step_px')),'Invalid rig limits.')
    track=[];part=[]
    for e in expr:
        need(keys(e,('tick','angle','sprite','curve','expression')) and type(e['tick']) is int and prev<e['tick']<len(d['origins'])
             and num(e['angle'],*constraints['wing_degrees']) and e['sprite'] in art_frames
             and e['curve'] in ('linear','ease','hold') and type(e['expression']) is str and 2<=len(e['expression'])<=40,
             'Invalid expression, keyframe or angle exceeds constraint.')
        track.append({k:e[k] for k in ('tick','angle','curve')});part.append({'tick':e['tick'],'frame':e['sprite']});prev=e['tick']
    need(track[0]['tick']==0,'Pose starts with a keyed sprite.')
    n=len(d['origins']);clip={'ticks':n,'bones':{bone_name:track},'parts':{bone_name:part},
        'events':[{'id':'studio-foot-plant','tick':0,'type':'cue','data':'contact','once':True}]}
    rig['clips']['studio-plant']=clip
    need(type(d['previews']) is list and 1<=len(d['previews'])<=12 and len(set(d['previews']))==len(d['previews'])
         and all(type(i) is int and 0<=i<n for i in d['previews']),'Invalid preview frame indexes.')
    motion={'version':1,'initial':'plant','states':{'plant':{'clip':'studio-plant'}},'transitions':[]}
    fk={'version':1,'motion':motion,'frames':[{'parameters':{},'origin':o} for o in d['origins']],
        'retarget':None,'preview':[],'onion':False}
    ik=deepcopy(fk);ik['preview']=d['previews'];ik['onion']=True
    for fr in ik['frames']:fr['ik']=[{'id':'fixed-contact','bones':d['chain'],'target':d['foot_target'],'bend':1}]
    files={}
    with tempfile.TemporaryDirectory(prefix='mossrig2d-') as td:
        p=Path(td);out=p/'runtime.rig.json';out.write_bytes(encode(rig))
        roots=Path(d['rig']['path']).parent
        for name,body in source_assets.items():
            rel=rig['assets'][name];q=Path(rel)
            need(not q.is_absolute() and '..' not in q.parts and str(roots/q)==srcparts[name]['path'],'Rig asset path differs from pinned asset.')
            target=p/q;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(body);files['runtime/'+rel]=body
        pal=p/'palette.scene.json';pal.write_bytes(palette)
        dial,outdir=exec_sample(ws.engine,p,'constrained',out,ik,pal,True)
        free,_=exec_sample(ws.engine,p,'fk',out,fk,pal,False)
        for rec in dial['preview']['frames']:
            f=outdir/rec['file'];b=f.read_bytes();need(sha(b)==rec['sha256'],'Native preview hash failed.')
            files[f'preview/east-{rec["index"]:02}.png']=b
            with Image.open(io.BytesIO(b)) as im:west=im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            files[f'preview/west-{rec["index"]:02}.png']=image_bytes(west)
        files['runtime/runtime.rig.json']=out.read_bytes();files['runtime/palette.scene.json']=palette
        files['runtime/play.profile.json']=encode(ik)
    def foot(report):
        return [f['pose']['bones'][d['chain'][-1]]['at'] for f in report['frames']]
    planted=foot(dial);raw=foot(free)
    continuity=[];wings=[]
    for row in dial['frames']:
        pose=row['pose'];bs=[pose['bones'][x]['at'] for x in d['chain']]
        lengths=[math.dist(a,b) for a,b in zip(bs,bs[1:])]
        anchors=[next(b for b in rig['bones'] if b['id']==q)['offset'] for q in d['chain'][1:]]
        need(max(abs(x-math.hypot(*y)) for x,y in zip(lengths,anchors))<=constraints['limb_delta_px'],
             'Native IK changed a bone length.')
        wing=next((m for m in pose.get('meshes',[]) if m['part']=='wing'),None)
        if wing:
            ox,oy=pose['bones']['wing']['at'];pts=[(x-ox,y-oy) for x,y in wing['vertices']]
            if wings:continuity.append(max(math.dist(a,b) for a,b in zip(wings[-1],pts)))
            wings.append(pts)
    need(wings and continuity and max(continuity)<=constraints['vertex_step_px'],'Mesh deformation exceeded continuity budget.')
    error=max(math.dist(v,d['foot_target']) for v in planted)
    need(error<=constraints['foot_error_px'],'Native IK failed to plant the foot.')
    stat={'schema':'mossrail.creative-rig2d/v1','mesh_audit':hits,'frames':n,'planted_max_error_px':error,
          'fk_drift_px':max(math.dist(v,raw[0]) for v in raw),'ik_drift_px':max(math.dist(v,planted[0]) for v in planted),
          'relative_mesh_max_step_px':max(continuity),'poses':expr,'constraints':constraints,'directions':{
            'east':'native sprite and bound mesh','west':'mirrored native preview; runtime uses horizontal presentation flip'},
          'native_sample_sha256':sha(encode(dial)),'native_preview':dial['preview'],
          'export_entry':'build/engine animation-2d sample play.profile.json --rig runtime.rig.json --palette palette.scene.json --out preview'}
    files['poses.json']=encode(dial)
    return stat,files
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',required=True);p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:r,fs=run(w,decode(w.read(a.job,128*1024)[0]))
        if not a.zip:sys.stdout.buffer.write(encode(r));return 0
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
            for n,v in sorted({**fs,'report.json':encode(r)}.items()):z.writestr(n,v)
        sys.stdout.buffer.write(b.getvalue());return 0
    except (Fault,OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as e:
        p.exit(2,encode(e.data if isinstance(e,Fault) else {'error':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
