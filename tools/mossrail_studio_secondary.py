"""Bake bounded cape, hair and accessory motion on native character poses."""
import argparse
import io
import math
import struct
import tempfile
from time import perf_counter
import zipfile
from pathlib import Path

from mossrail_document import Workspace,Fault,decode,encode,sha
from mossrail_studio_art_bible import require,keys,integer
from mossrail_studio_rig import make_clip,view
from mossrail_anim3d_native import sample,skin
from mossrail_studio_rig_character import build
from mossrail_studio_softcloth import simulate as cloth
from mossrail_studio_secondary_motion import simulate as chain

ROOT=Path(__file__).resolve().parents[1]


def offset(m,p):
    return [sum(m[4*j+i]*p[j] for j in range(3))+m[12+i] for i in range(3)]


def pack(track):
    """Deterministic signed 32-bit millimetres, fixed tracks across all frames."""
    require(type(track) is list and 1<=len(track)<=120 and all(len(r)==len(track[0]) for r in track)
            and 1<=len(track[0])<=512,'Invalid bake track size.')
    raw=bytearray(struct.pack('<4sHH',b'MSB1',len(track),len(track[0])))
    err=0
    for row in track:
        for p in row:
            require(len(p)==3 and all(math.isfinite(x) and abs(x)<10000 for x in p),'Bake position is out of bounds.')
            vals=[round(x*1000) for x in p]
            raw.extend(struct.pack('<3i',*vals))
            err=max(err,max(abs(n/1000-x) for n,x in zip(vals,p)))
    return bytes(raw),{'sha256':sha(bytes(raw)),'frame_count':len(track),'points_per_frame':len(track[0]),
                       'max_component_error_m':err,'encoding':'MSB1 Q-mm i32 little-endian'}


def extras(rig,pose,parts):
    rr={**rig,'parts':dict(rig['parts']),'triangles':[list(t) for t in rig['triangles']]}
    ss={**pose,'vertices':[list(p) for p in pose['vertices']]}
    layer={'cape':'clothes','hair-ribbon':'hair','accessory-strap':'accessory'}
    for name,points,faces in parts:
        nv=len(ss['vertices']);nt=len(rr['triangles'])
        ss['vertices'].extend(points);rr['triangles'].extend([i+nv for i in f] for f in faces)
        rr['parts'][name]={'layer':layer[name],'triangle_indices':list(range(nt,len(rr['triangles'])))}
    return rr,ss


def ribbon(points,width):
    v=[];f=[]
    for x,y,z in points:v.extend([[x-width/2,y,z],[x+width/2,y,z]])
    for i in range(len(points)-1):
        a=2*i;f.extend([[a,a+1,a+2],[a+1,a+3,a+2]])
    return v,f


def run(w,d,captures):
    require(keys(d,('rig','ticks','keyframes','profiles','wind','body_spheres','hair','accessory','captures'))
            and integer(d['ticks'],12,64) and type(d['profiles']) is dict and set(d['profiles'])=={'high','low'},
            'Invalid secondary-motion job.')
    ticks=d['ticks'];times=[i/60 for i in range(ticks)]
    rig=build(d['rig'])
    joints={j['id'] for j in rig['joints']}
    require({'root','head','arm-r'}<=joints,'Missing sockets in the rig.')
    require(type(d['keyframes']) is list and len(d['keyframes'])>=2,'Missing authored motion extremes.')
    k=[(a['tick']/60,a['angles']) for a in d['keyframes']]
    require(k[0][0]==0 and abs(k[-1][0]-times[-1])<1e-9,'Motion keys must cover the requested sequence.')
    require(type(d['captures']) is list and all(integer(t,0,ticks-1) for t in d['captures']),'Invalid requested capture.')
    clip=make_clip(rig,k)
    with tempfile.TemporaryDirectory(prefix='mossrail-secondary-') as tmp:
        folder=Path(tmp)
        native=sample(w.engine,clip,times,folder)
        ws=[dict(zip([j['id'] for j in native['joints']],r['world'],strict=True)) for r in native['samples']]
        gust=lambda i:[sum(g['acceleration'][axis] for g in d['wind'] if g['start']<=i<g['end']) for axis in range(3)]
        spheres=lambda world:[{'center':offset(world[s['bone']],s['offset']),'radius':s['radius']} for s in d['body_spheres']]
        def inp(spec):
            width=(spec['cols']-1)*spec['spacing']
            return [{'anchors':[offset(m['root'],[-width/2+col*spec['spacing'],.48,-.246]) for col in range(spec['cols'])],
                     'gust':gust(i),'spheres':spheres(m)} for i,m in enumerate(ws)]
        tracks={};notes={};mesh={}
        for name,spec in d['profiles'].items():
            frames=inp(spec)
            instant=perf_counter()
            q=cloth(spec,frames)
            ms=round((perf_counter()-instant)*1000,3)
            gauge=q['frames']
            require(all(a['finite'] for a in gauge),'Non-finite cloth output.')
            tracks[name]=[g['positions'] for g in gauge];mesh[name]=q['triangles']
            notes[name]={'frames':[{k:v for k,v in g.items() if k!='positions'} for g in gauge],
                         'max_penetration_m':max(g['max_penetration'] for g in gauge),
                         'max_constraint_error_m':max(g['max_constraint_error'] for g in gauge),
                         'ops_per_character':sum(g['operations'] for g in gauge),
                         'host_elapsed_ms_per_character':ms,
                         'max_per_tick_travel_m':max(math.dist(a,b) for p,q in zip(tracks[name],tracks[name][1:])
                                                     for a,b in zip(p,q,strict=True)),
                         'pins_exact':all(g['positions'][:spec['cols']]==a['anchors'] for g,a in zip(gauge,frames,strict=True))}
        low=d['profiles']['low']
        anchors=inp(low)
        tracks['mobile']=[[offset(m['root'],[-(low['cols']-1)*low['spacing']/2+x*low['spacing'],.48-y*low['spacing'],-.246])
                           for y in range(low['rows']) for x in range(low['cols'])] for m in ws]
        mesh['mobile']=mesh['low']
        notes['mobile']={'mode':'rigid-bind-follow','ops_per_character':0,'pins_exact':all(
            m[:low['cols']]==a['anchors'] for m,a in zip(tracks['mobile'],anchors,strict=True)),
            'collision_claim':False}
        secondary={}
        for name in ('hair','accessory'):
            s=d[name]
            loc=[offset(world[s['bone']],s['anchor']) for world in ws]
            dyn=chain(loc,s['offsets'],gravity=[0,-8,0],gusts=d['wind'],damping=.18,spheres=s['spheres'])
            simple=chain(loc,s['offsets'],static=True)
            tracks[name]=[f['points'] for f in dyn['frames']]
            tracks[name+'-mobile']=[f['points'] for f in simple['frames']]
            secondary[name]={'max_length_error':dyn['max_length_error'],'saturation_frames':dyn['saturation_frames'],
                             'max_penetration':dyn['max_penetration'],'mode':dyn['mode']}
        art={};bakes={}
        for n,track in tracks.items():
            art[f'{n}.mossbake'],bakes[n]=pack(track)
        if captures:
            times=[i/60 for i in d['captures']]
            poses=skin(w.engine,{'version':1,'clip':clip,'vertices':rig['vertices'],'triangles':rig['triangles']},times,folder)
            for i,s in zip(d['captures'],poses['samples'],strict=True):
                for name in ('high','mobile'):
                    streams=[('cape',tracks[name][i],mesh[name])]
                    for k,tag,width in (('hair','hair-ribbon',.025),('accessory','accessory-strap',.020)):
                        p=tracks[k if name=='high' else k+'-mobile'][i]
                        vs,fs=ribbon(p,width);streams.append((tag,vs,fs))
                    rr,ss=extras(rig,s,streams)
                    pics=view(w,f'secondary-{i:02d}-{name}',rr,ss,folder,25)
                    art[f'frame-{i:02d}-{name}.png']=pics['quarter']
    return {'schema':'mossrail.studio-secondary/v1','fps':60,'ticks':ticks,'profiles':notes,'chains':secondary,
            'bakes':bakes,'pose_sha256':sha(encode(native)),'comparison_notes':'Cloth uses torso/head spheres, not garment self-collision; mobile is rigid socket-follow, not device QA.'},art


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--job',required=True);p.add_argument('--zip',action='store_true');o=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:
            report,files=run(w,decode(w.read(o.job,192*1024)[0]),o.zip)
        if o.zip:
            out=io.BytesIO()
            with zipfile.ZipFile(out,'w') as z:
                z.writestr(zipfile.ZipInfo('review.json'),encode(report))
                for k,v in sorted(files.items()):z.writestr(zipfile.ZipInfo(k),v)
            import sys
            sys.stdout.buffer.write(out.getvalue())
        else:print(encode(report).decode(),end='')
    except (Fault,OSError,ValueError) as e:
        p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())


if __name__=='__main__':main()
