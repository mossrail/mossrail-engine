"""Render a local event sound bank and spatial stereo proof from game telemetry."""
import argparse,io,subprocess,sys,tempfile,zipfile
from pathlib import Path
from mossrail_document import Workspace,Fault,decode,encode,sha
from mossrail_studio_art_bible import keys,require
from mossrail_studio_chiptune import performance
from mossrail_studio_sound_analysis import analyze,compare
ROOT=Path(__file__).resolve().parents[1]
def render(w,d):
    require(keys(d,('replay','recipes','foley','surface_cutoff')),'Invalid authoring sound plan.')
    game,pin=performance(w,d['replay'])
    events=[];seq=[{'frame':i,'events':[]} for i in range(game['frame_count'])]
    offset=d['surface_cutoff']; totals={}
    for f in game['frames']:
        actor=next(x for x in f['entities'] if x['id']=='player')
        x=actor['pivot'][0];t=f['frame']
        for event in f['events']:
            k=event['type']
            if k=='step':
                base='step-stone' if x<offset else 'step-grate'
                slot=totals.get(base,0)%2
                totals[base]=totals.get(base,0)+1
                index=f'{base}-{slot}'
            elif k=='goal':
                index='relay-impact'
            elif k=='interact':
                index='briefing'
            else:continue
            unique=f'{index}-{t}'
            events.append({'frame':t,'input_event':k,'cue':index,'event_id':unique,'origin':[x,actor['pivot'][1]],'sample':t*800})
            seq[t]['events'].append({'type':unique})
    files={}; variations={}
    with tempfile.TemporaryDirectory(prefix='studio-sfx-') as tmp:
        p=Path(tmp)
        media=p/'media';media.mkdir()
        # Actual native oscillator + pitch sweep + ADSR; no OS sound backend.
        for k,recipe in d['recipes'].items():
            q=media/(k+'.json');q.write_bytes(encode(recipe))
            name=k+'.wav'
            for k2,seed in [(name,71),(k+'-variant.wav',72)]:
                subprocess.run([str(w.engine),'--sfx',str(q),'--out',str(media/k2),'--seed',str(seed)],
                               cwd=p,stdin=subprocess.DEVNULL,capture_output=True,check=True,timeout=10)
            main=(media/name).read_bytes();alt=(media/(k+'-variant.wav')).read_bytes()
            variants=compare(main,alt)
            files[name]=main
            variations[k]={'analysis':analyze(main,max_windows=12),'seed_variation':variants,
                            'recipe':recipe,'source':'C++ oscillator/ADSR/frequency sweep'}
        originals={}
        for k,ref in d['foley'].items():
            require(keys(ref,('path','sha256')),'Imported waveform requires a provenance pin.')
            b=w.read(ref['path'],2*1024*1024)[0];require(sha(b)==ref['sha256'],'Imported file pin mismatch.')
            (media/(k+'.wav')).write_bytes(b);originals[k]={'source':ref,'wave':analyze(b,max_windows=4)}
        def row(id,src,bus,event,pitch,at,duration,gain):
            path=src+'.wav'
            return {'id':id,'kind':'wav','path':path,'sha256':sha((media/path).read_bytes()),'bus':bus,'duration_ms':duration,
                    'gain':gain,'pitch':pitch,'position':at,**({'event':event} if event else {'start_ms':0,'loop':True})}
        score={'version':1,'rate':48000,'duration_ms':3500,'listener':{'position':[0,0,0],'velocity':[0,0,0],'yaw':0},
               'obstacles':[],
               'buses':[{'id':'steps','gain':.90,'effects':[{'type':'highpass','hz':90}]},
                        {'id':'events','gain':.82,'effects':[{'type':'lowpass','hz':4800}]},
                        {'id':'ambient','gain':.33,'effects':[{'type':'highpass','hz':45}]}],
               'sources':[row('stone-a','foley-walk','steps','step-stone-0',1.,[-.65,0,1.5],105,.68),
                          row('stone-b','foley-walk','steps','step-stone-1',1.13,[-.62,0,1.5],105,.58),
                          row('grate-a','grate-step','steps','step-grate-0',1.,[.8,0,1.1],120,.63),
                          row('grate-b','grate-step','steps','step-grate-1',.89,[.82,0,1.2],120,.63),
                          row('beam','relay-impact','events','relay-impact',1.,[.45,0,1.8],300,.63),
                          row('guard','briefing','events','briefing',1.,[.35,0,1.4],180,.55),
                          row('river','river','ambient',None,1.,[-.2,0,2.1],3500,.48)],'master':[{'type':'limiter','ceiling':.82}]}
        bank={q.get('event'):q for q in score['sources'] if q.get('event')}
        ambient=score['sources'][-1]
        score['sources']=[{**bank[e['cue']],'id':e['event_id'],'event':e['event_id']} for e in events]+[ambient]
        (p/'score.json').write_bytes(encode(score))
        (p/'timeline.json').write_bytes(encode({'version':1,'fps':60,'frame_count':len(seq),'frames':seq}))
        subprocess.run([sys.executable,str(ROOT/'tools/mossrail_audio_mix.py'),'--score',p/'score.json','--media-root',media,
                        '--telemetry',p/'timeline.json','--out',p/'mixed'],capture_output=True,check=True,timeout=15)
        mix=(p/'mixed/audio.wav').read_bytes();report=decode((p/'mixed/report.json').read_bytes())
    files['game-sfx.wav']=mix
    mix_summary=analyze(mix,max_windows=32)
    files['spectrogram.json']=encode(mix_summary)
    return {'schema':'mossrail.studio-sound-design/v1','telemetry_sha256':pin,'cues':events,'arrangement':score,
            'oscillators':variations,'imported_waveforms':originals,'mix_report':report,'mixed_analysis':mix_summary,
            'scope':'Software-only measurements; imported Foley-style waveform is a prior game file, no live field recording or subjective audio certification.'},files
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',required=True);p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:r,files=render(w,decode(w.read(a.job,128*1024)[0]))
        if a.zip:
            b=io.BytesIO()
            with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
                z.writestr(zipfile.ZipInfo('review.json'),encode(r))
                for k,v in files.items():z.writestr(k,v)
            sys.stdout.buffer.write(b.getvalue())
        else:sys.stdout.buffer.write(encode(r))
    except (Fault,OSError,ValueError,subprocess.SubprocessError) as e:
        p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e),'stderr':str(getattr(e,'stderr',b''))[:220]}).decode())
if __name__=='__main__':main()
