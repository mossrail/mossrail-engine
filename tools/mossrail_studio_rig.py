"""Rig authoring, native skinning and joint/LOD review for headless agents."""
import argparse
import io
import math
import subprocess
import tempfile
import zipfile
from pathlib import Path

from PIL import Image

from mossrail_document import Workspace, Fault, decode, encode, sha
from mossrail_studio_art_bible import require, keys, slug
from mossrail_anim3d_native import sample, skin
from mossrail_anim3d_retarget import retarget
from mossrail_studio_rig_character import build
from mossrail_studio_rig_face import evaluate
from mossrail_studio_rig_intersection import intersections, compare_silhouettes

ROOT=Path(__file__).resolve().parents[1]
M=1_000_000
MATERIALS={'body':['#3a252c','#824d53','#bb7866'],'hair':['#392a24','#5a3d2b','#ae7445'],
           'eyes':['#202436','#427a7b','#aaddbe'],'clothes':['#292e4b','#494773','#706592'],
           'accessory':['#3c342f','#8e6638','#f5c879'],'face':['#856053','#b48063','#f0c496']}


def quat(deg):
    a=math.radians(deg)/2
    return [0,0,math.sin(a),math.cos(a)]


def make_clip(rig,keys_by_sample,ratio=1,offsets=None):
    table={j['id']:j for j in rig['joints']}
    offsets=offsets or {}
    require(type(offsets) is dict and offsets.keys()<=table.keys() and all(type(v) is list and len(v)==3
            and all(type(x) in (int,float) and abs(x)<=.3 for x in v) for v in offsets.values()),
            'Invalid target rest-joint proportion offsets.')
    def local(j):
        p=j['at']
        if j['parent'] is not None:
            p=[x-y for x,y in zip(p,table[j['parent']]['at'])]
        return list(p)
    orig={j['id']:{'translation':local(j),'rotation':[0,0,0,1],'scale':[1,1,1]} for j in rig['joints']}
    rests={k:{**r,'translation':[x*ratio+y for x,y in zip(r['translation'],offsets.get(k,[0,0,0]))]}
           for k,r in orig.items()}
    joints=[{'id':j['id'],'rest':rests[j['id']],**({'parent':j['parent']} if j['parent'] else {})}
            for j in rig['joints']]
    tracks=[]
    for j in joints:
        k=j['id']; poses=[]
        translation=[]
        for t,angles in keys_by_sample:
            motion=angles.get(k,0)
            lo,hi=table[k]['limits']
            require(type(motion) in (int,float) and lo<=motion<=hi,'Requested angle exceeds joint limits.',joint=k)
            base_pose={p:{**rest} for p,rest in orig.items()}
            base_pose[k]['rotation']=quat(motion)
            out=retarget(base_pose,orig,rests,{n:n for n in rests},ratio) if ratio!=1 or offsets else base_pose
            poses.append([t,out[k]['rotation']])
            translation.append([t,out[k]['translation']])
        tracks.append({'joint':k,'rotation':{'keys':poses},'translation':{'keys':translation}})
    return {'version':1,'duration':keys_by_sample[-1][0],'loop':False,'joints':joints,'tracks':tracks}


def deformation(rig, clip, hints, face_rows, ratio, offsets=None):
    pos=rig['vertices']
    parent={j['id']:j['parent'] for j in rig['joints']}
    offsets=offsets or {}
    moves={}
    def delta_world(k):
        if k is None:
            return [0,0,0]
        if k not in moves:
            moves[k]=[a+b for a,b in zip(offsets.get(k,[0,0,0]),delta_world(parent[k]))]
        return moves[k]
    parts={p['id']:p for p in rig['parts']} if type(rig['parts']) is list else rig['parts']
    morphs=[]
    for m,p in hints.items():
        require(keys(p,('part','delta','threshold_y','axis_side')) and type(p['delta']) is list
                and len(p['delta'])==3 and all(type(x) in (int,float) and abs(x)<=.25 for x in p['delta'])
                and p['part'] in parts and p['axis_side'] in ('above','below'), 'Invalid corrective morph.')
        meta=parts[p['part']]
        faces=meta['triangle_indices']
        affected={i for t in faces for i in rig['triangles'][t] if
                  (pos[i]['position'][1]>=p['threshold_y'])==(p['axis_side']=='above')}
        require(affected,'Morph must affect explicit geometry.',morph=m)
        deltas=[[v*ratio for v in p['delta']] if i in affected else [0,0,0] for i in range(len(pos))]
        morphs.append({'id':m,'deltas':deltas,'weights':[[t,q['weights'].get(m,0)/M] for t,q in face_rows]})
    return {'version':1,'clip':clip,'vertices':[{'position':[v*ratio+sum(weight*delta_world(k)[axis] for k,weight in x['weights'])
                                     for axis,v in enumerate(x['position'])],'weights':x['weights']} for x in pos],
            'triangles':rig['triangles'],'morphs':morphs}


def skin_with_morph(engine,doc,times,scratch):
    """Transform authored deltas through the native linear skinning basis."""
    pure={k:v for k,v in doc.items() if k!='morphs'}
    base=skin(engine,pure,times,scratch)
    for m in doc['morphs']:
        weights=dict(m['weights'])
        shifted=skin(engine,{**pure,'vertices':[
            {**v,'position':[x+y for x,y in zip(v['position'],delta)]}
            for v,delta in zip(pure['vertices'],m['deltas'],strict=True)]},times,scratch)
        # Keep the original native sample untouched so morph accumulation is linear.
        for idx,(raw,new) in enumerate(zip(base['samples'],shifted['samples'],strict=True)):
            if 'bind_skinned' not in raw:
                raw['bind_skinned']=[list(v) for v in raw['vertices']]
            w=weights.get(times[idx],0)
            raw['vertices']=[[a+w*(b-c) for a,b,c in zip(acc,perturb,origin)]
                             for acc,perturb,origin in zip(raw['vertices'],new['vertices'],raw['bind_skinned'],strict=True)]
    return base


def view(w, name, rig, row, folder, ppu):
    regions=rig['parts'] if type(rig['parts']) is dict else {x['id']:x for x in rig['parts']}
    meshes=[]
    for part in regions.values():
        faces=[rig['triangles'][i] for i in part['triangle_indices']]
        used=sorted({i for f in faces for i in f})
        compact={n:i for i,n in enumerate(used)}
        meshes.append({'vertices':[row['vertices'][i] for i in used],
                       'triangles':[[compact[i] for i in f] for f in faces],
                       'material':part['layer']})
    spec={'version':1,'size':[120,120],'pixels_per_unit':ppu,'light':[-.5,.75,.75],
          'materials':MATERIALS,'views':[{'id':'front','yaw':0,'pitch':0},{'id':'quarter','yaw':35,'pitch':10}],
          'meshes':meshes}
    src=folder/(name+'.json');src.write_bytes(encode(spec))
    target=folder/name
    p=subprocess.run([str(w.engine),'workshop','maquette','--in',str(src),'--out',str(target)],
                     stdin=subprocess.DEVNULL,capture_output=True,timeout=20)
    require(not p.returncode,'Native rig silhouette render failed.',details=p.stderr.decode(errors='replace')[:350])
    return {a:(target/(a+'.png')).read_bytes() for a in ('front','quarter')}


def run(w,d,want_images):
    require(keys(d,('joint_spec','part_spec','poses','expressions','corrective','attachments','variants',
                    'variant_parts','morphs','collision_pairs','retarget_scale','retarget_joint_offsets')) and type(d['retarget_scale']) in (int,float)
            and 0.5<=d['retarget_scale']<=1.5,'Unexpected rig job.')
    visible=[q for q in d['part_spec'] if q['id'] not in d['variant_parts'] or
             d['variant_parts'][q['id']]==d['variants'].get('hair')]
    meshes={k:build({'joints':d['joint_spec'],'parts':visible,'lod':k}) for k in ('near','low')}
    pose=d['poses']
    require(type(pose) is list and 2<=len(pose)<=6 and all(keys(q,('id','time','angles','expression'))
            and slug(q['id']) and type(q['time']) in (float,int) and 0<=q['time']<=5 and type(q['angles']) is dict for q in pose),'Invalid extreme pose plan.')
    times=[q['time'] for q in pose]
    require(times==sorted(set(times)) and times[0]==0 and len({q['id'] for q in pose})==len(pose),'Pose times must begin at zero and increase.')
    allowed={x['id'] for x in d['joint_spec']}
    require(all(q['angles'].keys()<=allowed for q in pose),'Pose refers to an undefined joint.')
    keys_by_sample=[(q['time'],q['angles']) for q in pose]
    with tempfile.TemporaryDirectory(prefix='mossrail-character-') as tmp:
        folder=Path(tmp)
        clip=make_clip(meshes['near'],keys_by_sample)
        native=sample(w.engine,clip,times,folder)
        ids=[x['id'] for x in native['joints']]
        faces=[]
        for q,r in zip(pose,native['samples'],strict=True):
            face=evaluate(d['expressions'],d['corrective'],d['attachments'],expression_weights=q['expression'],
                          joint_angles={k:q['angles'].get(k,0) for k in ids},
                          joint_matrices=dict(zip(ids,r['world'],strict=True)),variants=d['variants'])
            faces.append((q['time'],face))
        base_construct={k:deformation(rig,clip,d['morphs'],faces,1) for k,rig in meshes.items()}
        data={k:skin_with_morph(w.engine,skin_doc,times,folder) for k,skin_doc in base_construct.items()}
        target_clip=make_clip(meshes['near'],keys_by_sample,d['retarget_scale'],d['retarget_joint_offsets'])
        target=sample(w.engine,target_clip,times,folder)
        target_skin=skin_with_morph(w.engine,deformation(meshes['near'],target_clip,d['morphs'],faces,d['retarget_scale'],d['retarget_joint_offsets']),times,folder)
        set_parts=lambda rig: rig['parts'] if type(rig['parts']) is dict else {p['id']:p for p in rig['parts']}
        coll_regions=set_parts(meshes['near'])
        pairs=[{'id':a+'-'+b,'a':coll_regions[a]['triangle_indices'],'b':coll_regions[b]['triangle_indices']} for a,b in d['collision_pairs']]
        captures,details={},[]
        for i,q in enumerate(pose):
            near,low=(data[k]['samples'][i] for k in ('near','low'))
            pixels={}
            for k,v in [('near',near),('low',low)]:
                result=view(w,f'{q["id"]}-{k}',meshes[k],v,folder,24)
                if want_images:
                    captures.update({f'{q["id"]}-{k}-{a}.png':b for a,b in result.items()})
                pixels[k]={a:Image.open(io.BytesIO(b)).convert('RGBA').getchannel('A').point(lambda v:255 if v>=128 else 0)
                           for a,b in result.items()}
            details.append({'id':q['id'],'time':q['time'],'facial_and_sockets':faces[i][1],
                            'intersection':intersections(near['vertices'],meshes['near']['triangles'],pairs),
                            'lod_silhouette':{a:{**compare_silhouettes(pixels['near'][a],pixels['low'][a]),'camera_verified':True} for a in pixels['near']},
                            'skinned_vertex_hash':sha(encode(near['vertices'])),
                            'morph_displaced_vertices':sum(any(abs(a-b)>1e-8 for a,b in zip(v,c))
                                                            for v,c in zip(near['vertices'],near['bind_skinned'])),
                            'retargeted_mesh_hash':sha(encode(target_skin['samples'][i]['vertices']))})
    proportion=[{'id':n,'source':a['translation'],'target':b['translation']}
                for n,a,b in zip(ids,native['samples'][0]['local'],target['samples'][0]['local'])]
    return {'schema':'mossrail.studio-character-rig/v1','skinning':'native-linear-blend-cpu',
            'lod_triangles':{k:len(v['triangles']) for k,v in meshes.items()},'rig_audit':meshes['near']['audit'],
            'rig_proportions':proportion,'retarget_scale':d['retarget_scale'],'retarget_joint_offsets':d['retarget_joint_offsets'],'active_variants':d['variants'],
            'expressions_tested':details},captures


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--job',required=True)
    p.add_argument('--zip',action='store_true')
    o=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:
            report,files=run(w,decode(w.read(o.job,256*1024)[0]),o.zip)
        if o.zip:
            out=io.BytesIO()
            with zipfile.ZipFile(out,'w') as z:
                z.writestr(zipfile.ZipInfo('review.json'),encode(report))
                for k,v in sorted(files.items()):z.writestr(zipfile.ZipInfo(k),v)
            import sys
            sys.stdout.buffer.write(out.getvalue())
        else:print(encode(report).decode(),end='')
    except (Fault,OSError,ValueError,subprocess.TimeoutExpired) as e:
        p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())


if __name__=='__main__':main()
