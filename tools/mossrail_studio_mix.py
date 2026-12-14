"""Device-specific offline mix profiles, loudness and localized audio captions."""
import argparse,io,json,re,subprocess,tempfile,zipfile,math,struct,wave
from pathlib import Path
from mossrail_document import Workspace,Fault,decode,encode,sha
from mossrail_studio_art_bible import keys,require,slug
from mossrail_audio_mix import compose
from mossrail_studio_chiptune import performance
from mossrail_studio_audio_captions import compile_captions,to_webvtt
ROOT=Path(__file__).resolve().parents[1]
def loudness(audio):
    q=subprocess.run(['ffmpeg','-hide_banner','-i','pipe:0','-af','loudnorm=I=-20:TP=-1.5:LRA=11:print_format=json',
                      '-f','null','-'],input=audio,capture_output=True,check=True,timeout=12)
    end=q.stderr.decode(errors='replace')
    x=re.search(r'\{\s*"input_i"[\s\S]+?\}',end)
    require(x is not None,'No returned EBU measurement.')
    j=json.loads(x[0])
    return {'integrated_lufs':float(j['input_i']),'true_peak_dbtp':float(j['input_tp']),
            'loudness_range_lu':float(j['input_lra']),'method':'FFmpeg loudnorm input on unnormalized render'}
def run(w,d):
    require(keys(d,('replay','media','profiles','locales','target_lufs','peak_limit')) and len(d['profiles'])==3,'Invalid audio accessibility plan.')
    game,pin=performance(w,d['replay'])
    scene={e['type']:f['frame'] for f in reversed(game['frames']) for e in f['events'] if e['type'] in ('interact','step','goal')}
    clips={};r={}
    track={'version':1,'fps':60,'frame_count':game['frame_count'],
           'frames':[{'frame':f['frame'],'events':[
               {'type':e['type']} for e in f['events'] if e['type'] in scene]} for f in game['frames']]}
    def energy(blob,start,stop):
        with wave.open(io.BytesIO(blob)) as reader:
            reader.setpos(start);raw=reader.readframes(stop-start)
        single=[(a+b)/65536 for a,b in struct.iter_unpack('<hh',raw)]
        return sum(v*v for v in single)/len(single)
    with tempfile.TemporaryDirectory(prefix='studio-mix-') as folder:
        p=Path(folder)
        for name,f in d['media'].items():
            require(slug(name) and keys(f,('path','sha256')),'Audio input must be pinned.')
            b=w.read(f['path'],2*1024*1024)[0];require(sha(b)==f['sha256'],'Pinned input changed.')
            (p/(name+'.wav')).write_bytes(b)
        def source(id,bus,media,tick,ms,gain,pan):
            return {'id':id,'bus':bus,'kind':'wav','path':media+'.wav','sha256':d['media'][media]['sha256'],
                    'start_ms':round(tick*1000/60),'duration_ms':ms,'gain':gain,'pan':pan}
        cues=[]
        for name,profile in d['profiles'].items():
            require(slug(name) and keys(profile,('music','dialogue','effects','pan_width','voice_eq','target_lufs')),
                    'Invalid named device profile.')
            rows=[source('score','music','chip',0,3500,.90,0),
                  source('guard','voice','spoken',scene['interact'],1395,1,0),
                  source('gate','sfx','impact',scene['interact'],350,.52,.72*profile['pan_width']),
                  source('steps','sfx','step',scene['step'],105,.58,-.55*profile['pan_width']),
                  source('exit','sfx','impact',scene['goal'],290,.42,.55*profile['pan_width'])]
            for q in rows:
                mapping={'guard':'interact','gate':'interact','steps':'step','exit':'goal'}
                if q['id'] in mapping:q.pop('start_ms');q['event']=mapping[q['id']]
            def make(duck=True):
                bed=[{'type':'highpass','hz':50}]
                if duck:bed.append({'type':'ducking','threshold':.019,'ratio':8,'attack_ms':12,'release_ms':180})
                return {'version':1,'rate':48000,'duration_ms':3500,
                        'listener':{'position':[0,0,0],'velocity':[0,0,0],'yaw':0},'obstacles':[],
                        'buses':[{'id':'music','gain':profile['music'],'effects':bed,**({'sidechain':'voice'} if duck else {})},
                                 {'id':'voice','gain':profile['dialogue'],'effects':[{'type':'eq','hz':1800,'q':.8,'db':profile['voice_eq']},
                                 {'type':'compressor','threshold':.14,'ratio':2.8,'attack_ms':7,'release_ms':100}]},
                                 {'id':'sfx','gain':profile['effects'],'effects':[{'type':'highpass','hz':110}]}],
                        'sources':rows,'master':[{'type':'limiter','ceiling':.78}]}
            mix,audio=compose(make(),track,p)
            measure=loudness(audio)
            lo,hi=profile['target_lufs']
            check=lo<=measure['integrated_lufs']<=hi and measure['true_peak_dbtp']<=d['peak_limit'] and mix['master']['clipped_samples']==0
            r[name]={'parameters':profile,'loudness':measure,'in_spec':check,'mix':mix}
            clips[name+'.wav']=audio
            if name=='headphones':
                # Eliminate source-timing differences: keep all parameters except the duck effect.
                def isolated(duck,bus):
                    q=make(duck)
                    for b in q['buses']:
                        if b['id']!=bus:b['gain']=0
                    return compose(q,track,p)[1]
                lookup={x['id']:x for x in mix['sources']}
                speech=lookup['guard'];a=speech['start'];b=a+speech['samples']
                duck=energy(isolated(True,'music'),a,b); bare=energy(isolated(False,'music'),a,b)
                voice=energy(isolated(True,'voice'),a,b); effect=energy(isolated(True,'sfx'),a,b)
                r[name]['ducking_probe']={'window':[a,b],'bed_power_ducked':duck,'bed_power_unmodified':bare,
                    'bed_attenuation_db':10*math.log10(bare/max(duck,1e-12)),
                    'voice_vs_bed_and_sfx_db':10*math.log10(voice/max(duck+effect,1e-12)),
                    'metric':'isolated PCM mono energy; proxy for audibility, not intelligibility'}
                for id,key,kind,prio,direction in [('guard','guard','dialogue',100,'center'),
                        ('gate','gate','sfx',75,'right'),('steps','steps','sfx',25,'left'),('exit','exit','sfx',70,'right')]:
                    q=lookup[id]; start=q['start'];end=start+q['samples']
                    cues.append({'id':id,'key':key,'start_sample':start,'end_sample':end,'kind':kind,
                                 'priority':prio,'direction':direction})
        captions={}
        for loc in sorted(d['locales']):
            c=compile_captions(cues,d['locales'],locale=loc,rate=48000,fallback='en',lanes=2)
            captions[loc]=c
            clips[loc+'.vtt']=to_webvtt(c).encode()
    return {'schema':'mossrail.studio-mix-access/v1','native_events':scene,'replay_sha256':pin,'profiles':r,
            'captions':captions,'caption_sources':cues,
            'scope':'Offline device profiles, actual FLITE English voice with bilingual captions. No intelligibility panel, measured level does not prove comprehension.'},clips
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',required=True);p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:r,files=run(w,decode(w.read(a.job,128*1024)[0]))
        if a.zip:
            b=io.BytesIO()
            with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
                z.writestr(zipfile.ZipInfo('review.json'),encode(r))
                for k,v in files.items():z.writestr(k,v)
            import sys
            sys.stdout.buffer.write(b.getvalue())
        else:print(encode(r).decode(),end='')
    except (Fault,OSError,ValueError,subprocess.SubprocessError) as e:p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())
if __name__=='__main__':main()
