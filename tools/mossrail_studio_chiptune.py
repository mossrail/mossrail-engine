"""Offline score, chiptune synthesis and reproducible adaptive game music."""
import argparse,array,io,math,random,struct,subprocess,tempfile,wave,zipfile
from pathlib import Path
from mossrail_document import Workspace,Fault,decode,encode,sha
from mossrail_studio_art_bible import require,keys,integer
from mossrail_studio_music_score import compile_score
from mossrail_studio_music_export import midi,tracker
ROOT=Path(__file__).resolve().parents[1]
def tone(w,p,duty,n):
    if w=='pulse':return 1. if p<duty else -1.
    if w=='triangle':return 1.-4*abs(p-.5)
    if w=='sine':return math.sin(2*math.pi*p)
    if w=='noise':return n
    raise ValueError('Invalid original chiptune oscillator.')
def wav(levels,rate):
    out=io.BytesIO()
    with wave.open(out,'wb') as f:
        f.setnchannels(2);f.setsampwidth(2);f.setframerate(rate)
        f.writeframes(struct.pack('<'+'h'*len(levels),*levels))
    return out.getvalue()
def performance(w, r):
    require(keys(r,('project','input','ticks')) and integer(r['ticks'],1,240),'Bad route cue source.')
    for k in ('project','input'):w.read(r[k],256*1024)
    with tempfile.TemporaryDirectory(prefix='mossrail-music-') as raw:
        out=Path(raw)/'game'
        p=subprocess.run([str(w.engine),'--project',r['project'],'--input',r['input'],'--headless','1',
                         '--frames',str(r['ticks']),'--out',str(out)],cwd=w.path,capture_output=True,check=True,timeout=16)
        telemetry=(out/'telemetry.json').read_bytes()
        g=decode(telemetry)
    return g,sha(telemetry)
def run(w,d):
    require(keys(d,('score','voices','replay','adaptive_event','alternate_event')),'Unexpected chiptune job.')
    score_doc=d['score'];g,src=performance(w,d['replay'])
    bpm=score_doc['bpm'];rate=score_doc['rate'];ppqn=score_doc['bar_ticks']//4;bars=len(score_doc['bars'])
    require(integer(rate,16000,48000) and integer(bars,2,16) and integer(ppqn,12,480),'Invalid offline audio budget.')
    # Actual authoritative cue ticks are mapped up to the next bar.
    clock={k:next((f['frame'] for f in g['frames'] if any(e['type']==k for e in f['events'])),None)
           for k in (d['adaptive_event'],d['alternate_event'])}
    require(all(x is not None for x in clock.values()),'Native replay did not emit a requested cue.')
    bar_seconds=240/bpm
    sequence={0:0}
    for ev,level in [(d['adaptive_event'],2),(d['alternate_event'],1)]:
        b=math.ceil((clock[ev]/g['fps'])/bar_seconds)
        require(b<bars,'Next musical bar was outside the score.',event=ev)
        sequence[b]=max(sequence.get(b,0),level)
    score=compile_score(score_doc,cues=[{'bar':b,'value':v} for b,v in sorted(sequence.items())])
    size=round(bar_seconds*rate*bars)
    require(size<=800000,'Chiptune sample budget exceeded.')
    mix=array.array('f',[0.])* (size*2)
    def ticks(x):return round(x*60*rate/(bpm*ppqn))
    ev=[{'tick':0,'type':'tempo','bpm':bpm},{'tick':0,'type':'loop_start'}]
    channels={key:j for j,key in enumerate(d['voices'])}
    for key,voice in d['voices'].items():
        require(keys(voice,('wave','duty','attack_ms','release_ms','gain','pan','program')) and voice['wave'] in ('pulse','triangle','sine','noise')
                and .05<=voice['duty']<=.95 and 1<=voice['attack_ms']<=90 and 1<=voice['release_ms']<=120
                and 0<=voice['gain']<=.5 and -.9<=voice['pan']<=.9,'Invalid authored voice.')
        ev.append({'tick':0,'type':'program','channel':channels[key],'program':voice['program']})
    note_witness=[]
    for index,n in enumerate(score['notes']):
        v=d['voices'][n['instrument']]
        a,b=ticks(n['tick']),ticks(n['end_tick'])
        require(0<=a<b<=size,'Score note has no bounded duration.')
        phase=0.;step=(440*2**((n['pitch']-69)/12))/rate
        att=max(1,round(v['attack_ms']*rate/1000));release=max(1,round(v['release_ms']*rate/1000))
        gen=random.Random(index+133)
        left=math.sqrt((1-v['pan'])*.5);right=math.sqrt((1+v['pan'])*.5)
        gain=v['gain']*n['velocity']/127
        for j in range(a,b):
            envelope=min(1,(j-a)/att,(b-1-j)/release)
            value=tone(v['wave'],phase,v['duty'],gen.uniform(-1.,1.) if v['wave']=='noise' else 0.)*gain*envelope
            phase=(phase+step)%1.
            mix[2*j]+=value*left;mix[2*j+1]+=value*right
        ch=channels[n['instrument']]
        ev.extend([{'tick':n['tick'],'type':'note_on','channel':ch,'note':n['pitch'],'velocity':n['velocity']},
                   {'tick':n['end_tick'],'type':'note_off','channel':ch,'note':n['pitch'],'velocity':0}])
        note_witness.append({'layer':n['layer'],'beat_tick':n['tick'],'samples':[a,b],'envelope_samples':[att,release]})
    end=score_doc['bar_ticks']*bars
    ev.append({'tick':end,'type':'loop_end'})
    precedence={'tempo':0,'loop_start':1,'program':2,'note_off':3,'note_on':4,'loop_end':5}
    ev.sort(key=lambda e:(e['tick'],precedence[e['type']],e.get('channel',-1),e.get('note',0)))
    # Explicit zero-boundary 8ms envelope for loop continuity; preserve bar lengths.
    edge=round(rate*.008); peak=0; clipped=0
    levels=[]
    for i in range(size):
        fade=min(1,i/edge,(size-1-i)/edge)
        for x in mix[2*i:2*i+2]:
            q=x*fade;peak=max(peak,abs(q));clipped+=abs(q)>1
            levels.append(max(-32768,min(32767,round(q*32767))))
    clip=wav(levels,rate)
    files={'ronda-loop.wav':clip,'ronda.midi':midi(ev,ppqn=ppqn,format=1,end_tick=end),
           'ronda-tracker.txt':tracker(ev,ppqn=ppqn,end_tick=end).encode()}
    return {'schema':'mossrail.studio-chiptune/v1','score':score,'runtime_ticks':clock,'adaptive_bars':sequence,
            'telemetry_sha256':src,'voices':d['voices'],'note_witness':note_witness,
            'wave':{'samples_per_channel':size,'rate':rate,'channels':2,'peak':peak,'clipped_samples':clipped,
                    'seam_delta':max(abs(a-b) for a,b in zip(levels[:2],levels[-2:])),'edge_ramp_samples':edge},
            'outputs':{k:sha(v) for k,v in files.items()},'scope':'Offline synthesized audio; no hardware or outside listener acceptance asserted.'},files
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
