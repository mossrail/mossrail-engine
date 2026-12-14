"""Compare control variants on identical input, then verify synchronized feedback."""
import argparse
import io
import subprocess
import sys
import tempfile
import wave
import zipfile
from pathlib import Path
from PIL import Image
from mossrail_document import Workspace,Fault,decode,encode
from mossrail_studio_art_bible import keys,require
from mossrail_studio_feel_motion import simulate as move
from mossrail_studio_feel_actions import simulate as actions
from mossrail_arena import run as arena,feedback_track
from mossrail_studio_vfx_combat import source,png
ROOT=Path(__file__).resolve().parents[1]
def preview(w,d):
    require(keys(d,('motion','terrain','input','action_map','presses','variants','arena','score','sprite','background')),'Invalid paired feel job.')
    comparisons={}
    for name,opts in d['variants'].items():
        axis=move({**d['motion'],**opts['motion']},d['terrain'],d['input'])
        combat=actions(len(d['input']),d['action_map'],d['presses'],buffer_ticks=opts['buffer_ticks'],assist=opts['assist'])
        comparisons[name]={'platform':axis,'action':combat}
    actual=arena(w,d['arena']);track=feedback_track(actual)
    frames_by_tick={q['tick']:q for q in actual['timeline']}
    cues=[{'tick':e['tick'],'frame':frames_by_tick[e['tick']]['display_tick'],'shake':e['shake'],
           'haptic':[28,18,12] if e['impact_style']=='critical' else [12],
           'kind':e['impact_style'],'sound':e['sound']} for e in actual['feedback']['cues'] if e['shake']>0]
    require(cues and frames_by_tick[cues[0]['tick']]['hold_ticks']>0,'Fixture failed to produce actual combat feedback.')
    haptics=ROOT/'tools/studio-feel-haptics.mjs'
    js="""const m=await import(process.argv[1]);let calls=[];let fn=(p)=>{calls.push(p); return true};
    const cue=JSON.parse(process.argv[2]);let e={pattern:cue.haptic};let yes=m.dispatchHaptic(e,{vibrate:fn});
    let no=m.dispatchHaptic(e,{enabled:false,vibrate:fn});
    let poses=[0,2,8].map(t=>m.impactPose(t,cue.shake,false));
    let quiet=m.impactPose(0,cue.shake,true);console.log(JSON.stringify({yes,no,calls,poses,quiet}));"""
    proc=subprocess.run(['node','--input-type=module','-e',js,str(haptics),encode(cues[0]).decode()],capture_output=True,check=True,timeout=8)
    visual=decode(proc.stdout)
    with tempfile.TemporaryDirectory(prefix='studio-feel-') as tmp:
        p=Path(tmp);(p/'track.json').write_bytes(encode(track)); score=w.read(d['score'],128*1024)[0];(p/'score.json').write_bytes(score)
        subprocess.run([sys.executable,str(ROOT/'tools/mossrail_audio_mix.py'),'--score',p/'score.json',
                        '--media-root',p,'--telemetry',p/'track.json','--out',p/'render'],
                       capture_output=True,check=True,timeout=12)
        audio=decode((p/'render/report.json').read_bytes()); blob=(p/'render/audio.wav').read_bytes()
    with wave.open(io.BytesIO(blob)) as sound:
        require(sound.getframerate()==48000 and sound.getnframes()==48000,'Mixer did not write expected PCM.')
    bg=source(w,d['background']).crop((0,48,280,180)); pawn=source(w,d['sprite'])
    shots={}
    for name,c in comparisons.items():
        x,y=c['platform']['frames'][-1]['position']
        im=bg.copy()
        x,y=36+int(x/150),103-int(y/130)
        im.alpha_composite(pawn,(min(255,max(0,x))-pawn.width//2,min(126,max(24,y))-pawn.height))
        shots[name+'-motion.png']=png(im)
    for i,pose in enumerate(visual['poses']):
        x,y=round(pose['shakeX']),round(pose['shakeY']);sx,sy=pose['scaleX'],pose['scaleY']
        im=bg.copy(); spr=pawn.resize((max(1,round(pawn.width*sx)),max(1,round(pawn.height*sy))),Image.Resampling.NEAREST)
        im.alpha_composite(spr,(142+x-spr.width//2,85+y-spr.height))
        shots[f'impact-{i}.png']=png(im)
    return {'schema':'mossrail.studio-game-feel/v1','variants':comparisons,'cue_frames':cues,'visual_haptic_probe':visual,
            'pair_source_identical':True,'samples':[{k:r[k] for k in ('id','start','frames') if k in r} for r in audio['sources']],
            'clock':actual['timeline'],'limits':'simulation tick latency, scripted A/B not human playtest, haptics tested with injected browser function only'}, {**shots,'feedback.wav':blob}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',required=True);p.add_argument('--zip',action='store_true');o=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:r,assets=preview(w,decode(w.read(o.job,128*1024)[0]))
        if o.zip:
            b=io.BytesIO()
            with zipfile.ZipFile(b,'w') as z:
                z.writestr(zipfile.ZipInfo('review.json'),encode(r))
                for k,v in assets.items():z.writestr(zipfile.ZipInfo(k),v)
            sys.stdout.buffer.write(b.getvalue())
        else:sys.stdout.buffer.write(encode(r))
    except (Fault,OSError,ValueError,subprocess.SubprocessError) as e:p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())
if __name__=='__main__':main()
