"""Truthful gameplay trailer with beat-aligned native captures and store presets."""
import argparse,io,subprocess,tempfile,zipfile
from pathlib import Path
from PIL import Image
from mossrail_document import Workspace,Fault,decode,encode,sha
from mossrail_studio_art_bible import keys,require,integer
from mossrail_studio_vfx_combat import source
from mossrail_studio_cinema import ff
ROOT=Path(__file__).resolve().parents[1]
def run(w,d):
    require(keys(d,('project','input','title_card','music','bpm','shots','locales','profiles'))
            and d['bpm']==120 and type(d['shots']) is list and 4<=len(d['shots'])<=8
            and set(d['locales'])=={'pt-BR','en'},'Invalid trailer job.')
    reg={}
    for k in ('project','input'):
        raw=w.read(d[k],512*1024)[0];reg[k]=sha(raw)
    title=source(w,d['title_card'])
    frames=0;shots=[];times=set()
    for s in d['shots']:
        require(keys(s,('id','kind','duration','start_game_tick','description')) and integer(s['duration'],15,90)
                and s['duration']%15==0 and s['kind'] in ('title','gameplay'),'Unquantized or invalid trailer shot.')
        require(s['start_game_tick'] is None if s['kind']=='title' else integer(s['start_game_tick'],0,233),
                'Gameplay imagery must point to native recorded frames.')
        if s['kind']=='gameplay':
            times.update(s['start_game_tick']+2*i for i in range(s['duration']))
        shots.append({**s,'start_output_frame':frames,'start_music_sample_at_24k':frames*800})
        frames+=s['duration']
    require(times and max(times)<240 and frames<=210,'Trailer takes too long for this capture gate.')
    music=d['music'];raw=w.read(music['path'],2*1024*1024)[0]
    require(sha(raw)==music['sha256'],'Soundtrack pin changed.')
    assets={};samples=[];products={}
    with tempfile.TemporaryDirectory(prefix='studio-trailer-') as tmp:
        p=Path(tmp);(p/'score.wav').write_bytes(raw)
        native=p/'native'
        proc=subprocess.run([str(w.engine),'--project',str(w.path/d['project']),'--input',str(w.path/d['input']),
                             '--frames',str(max(times)+1),'--scale','1','--screenshots','1','--capture','1','--out',str(native)],
                            cwd=w.path,stdin=subprocess.DEVNULL,capture_output=True,check=True,timeout=25)
        telemetry=(native/'telemetry.json').read_bytes()
        g=decode(telemetry)
        require(g['fps']==60 and g['resolution']==[320,180],'Unexpected authentic gameplay format.')
        for s in shots:
            first=s['start_output_frame']
            for i in range(s['duration']):
                out=p/f'frame-{first+i:03}.png'
                if s['kind']=='gameplay':
                    t=s['start_game_tick']+2*i
                    b=(native/f'frame_{t:05d}.png').read_bytes();out.write_bytes(b)
                    samples.append({'output':first+i,'game_tick':t,'rgba_png_sha256':sha(b),
                                    'native_events':[x['type'] for x in g['frames'][t]['events']]})
                else:
                    # Center-crop only the promotional card. Gameplay is never
                    # redrawn, scripted visually, cropped, or retouched.
                    iw,ih=title.size; cw,ch=min(iw,round(ih*16/9)),min(ih,round(iw*9/16))
                    x,y=(iw-cw)//2,(ih-ch)//2
                    title.crop((x,y,x+cw,y+ch)).resize((320,180),Image.Resampling.LANCZOS).convert('RGB').save(out)
        for k,dim in d['profiles'].items():
            require(k in ('store-hd','compact-hd') and dim in ([1920,1080],[1280,720]),'Unknown local store-delivery preset.')
            dest=k+'.mp4'
            ff(['-framerate','30','-i','frame-%03d.png','-i','score.wav','-vf',f'scale={dim[0]}:{dim[1]}:flags=neighbor',
                '-t',str(frames/30),'-c:v','libx264','-preset','fast','-crf','21','-threads','2','-pix_fmt','yuv420p',
                '-af','afade=t=out:st='+str(frames/30-.18)+':d=0.18','-c:a','aac','-b:a','128k','-movflags','+faststart',dest],p)
            q=subprocess.run(['ffprobe','-v','error','-show_streams','-of','json',str(p/dest)],cwd=p,stdin=subprocess.DEVNULL,
                             check=True,capture_output=True,timeout=10)
            assets[dest]=(p/dest).read_bytes();products[k]={'streams':decode(q.stdout)['streams'],'sha256':sha(assets[dest])}
        card=Image.open(p/'frame-000.png')
        card.resize((640,360),Image.Resampling.NEAREST).save(p/'banner.png')
        assets['banner.png']=(p/'banner.png').read_bytes()
        assets['store-metadata.json']=encode(d['locales'])
    return {'schema':'mossrail.studio-trailer/v1','pins':{**reg,'game_telemetry':sha(telemetry),'imagegen_card':d['title_card']['sha256']},
            'sources':shots,'gameplay_frame_map':samples,'gameplay_ratio':len(samples)/frames,
            'fps':30,'length_frames':frames,'outputs':products,'released':False,
            'scope':'Private gameplay promo; title/banner non-gameplay marked in source list. Store preset names do not claim platform acceptance.'},assets
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',required=True);p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:r,files=run(w,decode(w.read(a.job,128*1024)[0]))
        if a.zip:
            b=io.BytesIO()
            with zipfile.ZipFile(b,'w') as z:
                z.writestr('review.json',encode(r))
                for k,v in sorted(files.items()):z.writestr(k,v)
            import sys
            sys.stdout.buffer.write(b.getvalue())
        else:print(encode(r).decode(),end='')
    except (Fault,OSError,ValueError,subprocess.SubprocessError) as e:p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())
if __name__=='__main__':main()
