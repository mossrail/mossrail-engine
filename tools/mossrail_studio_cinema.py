"""Storyboard animatic and native Ronda Neon cinematic with safe skip commits."""
import argparse,base64,io,subprocess,tempfile,zipfile
from pathlib import Path
from PIL import Image
from mossrail_document import Workspace,Fault,decode,encode,sha
from mossrail_studio_art_bible import require,keys,integer
from mossrail_studio_vfx_combat import source,png
from mossrail_cinematic import render as cinematic
ROOT=Path(__file__).resolve().parents[1]
def ff(args,cwd):
    q=subprocess.run(['ffmpeg','-hide_banner','-loglevel','error',*args],cwd=cwd,stdin=subprocess.DEVNULL,capture_output=True,timeout=22)
    require(q.returncode==0,'Could not encode cinematic.',diagnostic=q.stderr.decode(errors='replace')[:180])
def movie(p,frames,sound,out,fps):
    ff(['-framerate',str(fps),'-i',frames,'-i',sound,'-vf','scale=640:360:flags=neighbor',
        '-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart','-shortest',out],p)
    v=subprocess.run(['ffprobe','-v','error','-show_streams','-of','json',str(p/out)],cwd=p,stdin=subprocess.DEVNULL,capture_output=True,check=True,timeout=10)
    return decode(v.stdout)['streams']
def commit(report,base,map_):
    state=dict(base);used=[]
    for e in report['events']:
        name=e['name']
        if name in map_:
            require(name not in used,'Repeated cinematic state event.')
            used.append(name);state.update(map_[name])
    require(state.get('gate-open') is True and state.get('briefed') is True,'Cinematic may not leave the route locked.')
    return {'state':state,'events_committed':used,'state_sha256':sha(encode(state))}
def run(w,d,with_media):
    require(keys(d,('art','audio','fps','shots','initial','effects')) and integer(d['fps'],4,12)
            and type(d['shots']) is list and len(d['shots'])==3,'Invalid authored cinematic.')
    art={k:source(w,pin) for k,pin in d['art'].items()}
    sb=art['storyboard'];sw=sb.width//3
    story=[sb.crop((i*sw,0,(i+1)*sw,sb.height)).resize((320,180),Image.Resampling.NEAREST) for i in range(3)]
    path=[('rain-court','street',(0,0),0),('keeper','guard',(171,114),2),('courier','hero',(129,114),2),
          ('gate-canopy','roof',(238,86),0)]
    nodes=[];sprites={}
    def tr(x,y,scale=1):return {'position':[x,y],'rotation_degrees':0,'scale':[scale,scale]}
    for n,k,(x,y),mult in path:
        im=art[k];pivot=[0,0] if k=='street' else [im.width//2,im.height-1]
        nodes.append({'id':n,'parent':None,'local':tr(x,y,mult or 1)})
        sprites[n]={'data':'data:image/png;base64,'+base64.b64encode(png(im)).decode(),
                    'frame_width':im.width,'frame_height':im.height,'frames':1,'fps':1,'pivot':pivot}
    scene={'version':1,'nodes':nodes,'visual':{'sprites':sprites,'camera':{'x':160,'y':100,'width':320,'height':180},
           'motion':{'duration':4.5,'tracks':{'courier':[{'t':0,'local':tr(129,114,2)},{'t':1.2,'local':tr(129,114,2)},
                                                        {'t':2.6,'local':tr(139,114,2)},{'t':4.5,'local':tr(199,117,2)}]}}}}
    sequence={}; shotlist=[]
    with tempfile.TemporaryDirectory(prefix='studio-cinema-') as tmp:
        p=Path(tmp);(p/'scene.json').write_bytes(encode(scene))
        for k,r in d['audio'].items():
            b=w.read(r['path'],2*1024*1024)[0];require(sha(b)==r['sha256'],'Soundtrack pin changed.')
            (p/(k+'.wav')).write_bytes(b)
        for i,s in enumerate(d['shots']):
            require(keys(s,('id','duration','source','rail','lens','lighting','caption','audio','markers')) and
                    integer(s['lens'],100,160),'Bad shot/lens.')
            id=s['id'];n=s['duration']; x0,y0,x1,y1=s['rail']
            sequence[id]={'duration_ms':n,'source_ms':s['source'],'rail':[{'at_ms':0,'x':x0,'y':y0},{'at_ms':n,'x':x1,'y':y1}],
                          'next':d['shots'][i+1]['id'] if i<2 else None,'choices':{},
                          'transition':{'in_ms':100 if not i else 0,'out_ms':150 if i==2 else 0},
                          'post':{'exposure_pct':s['lighting'],'letterbox_px':10,'focus_rect':None,'blur_radius':0},
                          'audio':[{'path':a+'.wav','offset_ms':0,'gain_pct':gain} for a,gain in s['audio']],
                          'subtitles':[{'from_ms':140,'to_ms':n-80,'text':s['caption']}],
                          'events':[{'at_ms':t,'name':name} for t,name in s['markers']],'lip_node':None}
            shotlist.append({'id':id,'virtual_lens_pct':s['lens'],'first_camera':[x0,y0],'last_camera':[x1,y1],
                             'exposure_pct':s['lighting'],'source_time_ms':s['source'],'storyboard_panel':i+1})
        staged={'schema':'mossrail.cinematic/v1','scene':'scene.json','fps':d['fps'],'entry':d['shots'][0]['id'],'shots':sequence}
        (p/'sequence.json').write_bytes(encode(staged))
        with Workspace(p,w.engine,read_only=True) as v:
            shown=cinematic(v,{'sequence':'sequence.json','choices':None,'skip':False,'out':p/'native'})
            skipped=cinematic(v,{'sequence':'sequence.json','choices':None,'skip':True,'out':None})
        a,b=[commit(x,d['initial'],d['effects']) for x in (shown,skipped)]
        require(a==b and not skipped['frames'],'Skip altered state or produced visible frames.')
        dur=shown['timeline']['duration_ms']
        files={'subtitles.srt':(p/'native/subtitles.srt').read_bytes()}
        streams={}; lenses={s['id']:s['lens'] for s in d['shots']}
        if with_media:
            for i,frame in enumerate(shown['frames']):
                sh=next(j for j,q in enumerate(shotlist) if q['id']==frame['shot'])
                im=Image.open(p/'native'/frame['file']).convert('RGB')
                factor=lenses[frame['shot']]
                x,y=im.size
                if factor>100:
                    r,t=round(x*100/factor),round(y*100/factor)
                    dx,dy=(x-r)//2,(y-t)//2
                    caption_band=im.crop((0,y-35,x,y))
                    im=im.crop((dx,dy,dx+r,dy+t)).resize((x,y),Image.Resampling.NEAREST)
                    im.paste(caption_band,(0,y-35))
                im.save(p/f'final-{i:03}.png');story[sh].save(p/f'animatic-{i:03}.png')
            for kind in ('animatic','final'):
                name=kind+'.mp4'
                streams[kind]=movie(p,kind+'-%03d.png','native/audio.wav',name,d['fps'])
                files[name]=(p/name).read_bytes()
        return {'schema':'mossrail.studio-cinema/v1','shots':shotlist,'timeline':shown['timeline'],
                'native_frames':[{k:x[k] for k in ('shot','time_ms','camera')} for x in shown['frames']],
                'audio':shown['audio'],'subtitles':shown['subtitles'],'duration_ms':dur,
                'viewed':a,'skipped':b,'skip_rendered_frames':len(skipped['frames']),
                'streams':streams,'storyboard_pin':d['art']['storyboard']['sha256'],
                'scope':'Local standalone cinematic uses original generated sprites; state commit is a portable demo receipt, not injected into existing game saves.'},files
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',required=True);p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:r,files=run(w,decode(w.read(a.job,128*1024)[0]),a.zip)
        if a.zip:
            b=io.BytesIO()
            with zipfile.ZipFile(b,'w') as z:
                z.writestr('review.json',encode(r))
                for k,v in files.items():z.writestr(k,v)
            import sys
            sys.stdout.buffer.write(b.getvalue())
        else:print(encode(r).decode(),end='')
    except (Fault,OSError,ValueError,subprocess.SubprocessError) as e:p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())
if __name__=='__main__':main()
