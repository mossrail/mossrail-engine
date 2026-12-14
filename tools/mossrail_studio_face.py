"""Render a directed close-up from real local speech timing and native skin."""
import argparse
import io
import math
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from PIL import Image

from mossrail_document import Fault,Workspace,decode,encode,sha
from mossrail_studio_art_bible import integer,keys,require
from mossrail_studio_rig_character import build
from mossrail_studio_rig import make_clip,MATERIALS
from mossrail_anim3d_native import skin
from mossrail_studio_face_geometry import deform
from mossrail_studio_face_timeline import sample
from mossrail_studio_flite_cues import synthesize

ROOT=Path(__file__).resolve().parents[1]
MAPS={'closed': {'p','b','m'}, 'round':{'ow','oy','uw','uh','w','ao','r'},
      'wide':{'iy','ih','ey','eh','y','s','z','ch','sh','jh','zh','f','v','th','dh'},
      'open':{'aa','ae','ah','aw','ax','ay','er','hh','l','n','ng','d','t','k','g'},
      'rest':{'pau','sil','#','sp'}}


def spans(timing,fps,frames):
    source=timing['segments']
    table={}
    for v,phones in MAPS.items():
        for name in phones:table[name]=v
    rows=[]; clock=[]; skipped=[]; max_error=0
    for word in source:
        code=word['phoneme']
        a=round(word['start_sample']*fps/timing['rate']);b=round(word['end_sample']*fps/timing['rate'])
        a=min(frames,a);b=min(frames,b)
        if b<=a:
            skipped.append(code)
            continue
        mapped=table.get(code,'open')
        rows.append({'start':a,'end':b,'phoneme':code})
        clock.append({'phoneme':code,'viseme':mapped,'range_ticks':[a,b],
                      'span_ms':[word['start_ms'],word['end_ms']]})
        max_error=max(max_error,abs(a/fps*1000-word['start_ms']),abs(b/fps*1000-word['end_ms']))
        table[code]=mapped
    return rows,table,clock,skipped,max_error


def draw(w,folder,i,rig,vertices):
    parts=[]
    center=[0,1.695,.01]
    allowed={'face','eyes','hair','clothes'}
    for name,r in rig['parts'].items():
        if r['layer'] not in allowed or name=='coat':
            continue
        ts=[rig['triangles'][t] for t in r['triangle_indices']]
        idx=sorted({j for row in ts for j in row})
        mapping={v:u for u,v in enumerate(idx)}
        parts.append({'vertices':[[4*(a-b) for a,b in zip(vertices[j],center)] for j in idx],
                      'triangles':[[mapping[j] for j in t] for t in ts],'material':'mouth' if name=='mouth' else r['layer']})
    spec={'version':1,'size':[120,120],'pixels_per_unit':27.5,'light':[-.5,.9,.85],
          'materials':{**MATERIALS,'mouth':['#542e33','#89434b','#c96972']},'views':[{'id':'close-up','yaw':12,'pitch':5}],'meshes':parts}
    path=folder/'take.json';path.write_bytes(encode(spec))
    out=folder/'shot'
    cmd=[str(w.engine),'workshop','maquette','--in',str(path),'--out',str(out)]
    q=subprocess.run(cmd,stdin=subprocess.DEVNULL,capture_output=True,timeout=15)
    require(q.returncode==0,'Native facial close-up render failed.',error=q.stderr.decode(errors='replace')[:180])
    im=Image.open(out/'close-up.png').convert('RGBA')
    back=Image.new('RGB',im.size,(21,27,41));back.paste(im,(0,0),im.getchannel('A'))
    storage=folder/f'frame-{i:03}.png'
    back.save(storage)
    shutil.rmtree(out)
    return storage


def run(w,d,make_video=True):
    require(keys(d,('rig','line','fps','emotions','gaze','gestures','beats','tail_frames'))
            and integer(d['fps'],20,40) and integer(d['tail_frames'],1,8),'Invalid facial performance job.')
    wav,timing=synthesize(d['line'])
    fps=d['fps'];frames=math.ceil(timing['frames']/timing['rate']*fps)+d['tail_frames']
    require(12<=frames<=88,'Speech exceeds the bounded facial review shot.')
    rows,mapping,clock,skipped,sync=spans(timing,fps,frames)
    # Silence still occupies the sample timeline but has no articulation.
    active=[r for r in rows if mapping[r['phoneme']]!='rest']
    timeline=sample(frames,phonemes=active,visemes={k:v for k,v in mapping.items() if v!='rest'},
                    emotions=d['emotions'],gaze=d['gaze'],gestures=d['gestures'],beats=d['beats'],coarticulation=2)
    rig=build(d['rig'])
    clip=make_clip(rig,[(0,{}),(frames/fps,{})])
    exported={}
    y=[]
    with tempfile.TemporaryDirectory(prefix='mossrail-facial-') as tmp:
        folder=Path(tmp)
        fo=folder/'line.wav';fo.write_bytes(wav)
        for pose in timeline['frames']:
            weights=pose['weights'];vis=pose['visemes'];gaze=pose['gaze']
            val=lambda k: min(1,max(0,weights.get(k,0)))
            k=pose['tick']
            mouth={n:min(1,max(0,vis.get(n,0))) for n in ('open','wide','round','closed')}
            factor=max(1.,sum(mouth.values()))
            field={'visemes':{n:x/factor for n,x in mouth.items()},
                   'blink':{'left':val('blink-l'),'right':val('blink-r')},
                   'gaze':[min(1,max(-1,gaze['yaw_deg']/28)),min(1,max(-1,gaze['pitch_deg']/18))],
                   'brow':{'left':min(1,max(-1,val('curious')+val('brow-micro')-val('tense'))),
                           'right':min(1,max(-1,val('curious')-val('tense')*.7))}}
            blend=deform(rig,field)
            result=skin(w.engine,{'version':1,'clip':clip,'vertices':blend['vertices'],'triangles':blend['triangles']},
                        [k/fps],folder)['samples'][0]
            y.append({'tick':k,'audio_sample':round(k*timing['rate']/fps),'layer':field,'readings':blend['receipt'],
                      'deformed_vertex_sha256':sha(encode(result['vertices']))})
            if make_video:
                snap=draw(w,folder,k,rig,result['vertices'])
                if k in (0,6,12,frames//2,frames-1):
                    exported[snap.name]=snap.read_bytes()
        av=None
        if make_video:
            video=folder/'closeup.mp4'
            cmd=['ffmpeg','-hide_banner','-loglevel','error','-framerate',str(fps),'-i','frame-%03d.png',
                 '-i','line.wav','-vf','scale=360:360:flags=neighbor','-af','apad',
                 '-t',str(frames/fps),'-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-c:a','aac','-b:a','96k',
                 '-movflags','+faststart','closeup.mp4']
            proc=subprocess.run(cmd,cwd=folder,stdin=subprocess.DEVNULL,capture_output=True,timeout=30)
            require(proc.returncode==0,'Could not mux close-up audio and video.',error=proc.stderr.decode(errors='replace')[:180])
            probe=subprocess.run(['ffprobe','-v','error','-show_streams','-of','json',str(video)],
                                 stdin=subprocess.DEVNULL,capture_output=True,timeout=8,check=True)
            av=decode(probe.stdout)
            exported['closeup.mp4']=video.read_bytes();exported['line.wav']=wav
    return {'schema':'mossrail.facial-performance/v1','voice':timing,'frames':frames,'fps':fps,
            'phoneme_timing':clock,'subframe_phones':skipped,'max_quantization_ms':sync,
            'directed_timeline':timeline,'geometry':y,'media':av,'source':'actual local speech, authored emotion/gesture layer and C++ skinning'},exported


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--job',required=True);p.add_argument('--zip',action='store_true')
    o=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:
            report,artifacts=run(w,decode(w.read(o.job,192*1024)[0]),o.zip)
        if o.zip:
            b=io.BytesIO()
            with zipfile.ZipFile(b,'w') as z:
                z.writestr(zipfile.ZipInfo('review.json'),encode(report))
                for k,v in sorted(artifacts.items()):z.writestr(zipfile.ZipInfo(k),v)
            import sys
            sys.stdout.buffer.write(b.getvalue())
        else:print(encode(report).decode(),end='')
    except (Fault,OSError,ValueError,subprocess.SubprocessError) as e:
        p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())


if __name__=='__main__':main()
