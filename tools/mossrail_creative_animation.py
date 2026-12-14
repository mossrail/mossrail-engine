"""Raster animation with linked generated cels and a millisecond timeline."""
import argparse,io,struct,sys,wave,zipfile
from array import array
from pathlib import Path
from PIL import Image
from mossrail_document import Workspace,Fault,decode,encode,sha
from mossrail_studio_sprite_replay import source
from mossrail_studio_sprite_sheet import inspect_sheet
from mossrail_studio_pixel_layers import onion

ROOT=Path(__file__).resolve().parents[1]
def need(v,msg):
    if not v:raise ValueError(msg)
def keys(x,k):return type(x) is dict and x.keys()==set(k)
def integer(x,a,b):return type(x) is int and a<=x<=b
def pair(v,a,b):return type(v) is list and len(v)==2 and all(integer(q,a,b) for q in v)
def ident(s):return type(s) is str and 1<=len(s)<=52 and all(c.isascii() and (c.isalnum() or c in '_-') for c in s)
def pinned(ws,row,cap):
    need(keys(row,('path','sha256')),'Asset must be pinned.')
    b=ws.read(row['path'],cap)[0];need(sha(b)==row['sha256'],'Asset hash mismatch.')
    return b
def png(im):
    b=io.BytesIO();im.save(b,format='PNG');return b.getvalue()
def apng(frames,ms):
    b=io.BytesIO();frames[0].save(b,format='PNG',save_all=True,append_images=frames[1:],duration=ms,loop=0,disposal=0,blend=0)
    return b.getvalue()
def gif(frames,ms):
    fs=[]
    for im in frames:
        buf=im.convert('RGB').quantize(colors=255,method=Image.Quantize.MEDIANCUT,dither=Image.Dither.NONE)
        buf.paste(255,mask=im.getchannel('A').point(lambda a:255 if a<128 else 0))
        pal=buf.getpalette();buf.putpalette(pal[:765]+[0,0,0]);buf.info['transparency']=255
        fs.append(buf)
    b=io.BytesIO();fs[0].save(b,format='GIF',save_all=True,append_images=fs[1:],duration=ms,loop=0,disposal=2,
                            optimize=False,transparency=255,background=255)
    return b.getvalue()
def media_timing(data):
    with Image.open(io.BytesIO(data)) as im:
        details=[]
        for k in range(im.n_frames):
            im.seek(k);details.append({'duration_ms':round(im.info.get('duration',0)),'rgba_sha256':sha(im.convert('RGBA').tobytes())})
        return details
def mix(ws,a,timeline,total):
    need(keys(a,('source','event','length_ms','gain_pct')) and ident(a['event']) and integer(a['length_ms'],10,250)
         and integer(a['gain_pct'],1,150),'Invalid audio sample cue.')
    raw=pinned(ws,a['source'],4*1024*1024)
    with wave.open(io.BytesIO(raw),'rb') as f:
        rate,c,w=f.getframerate(),f.getnchannels(),f.getsampwidth()
        need(rate in (24000,48000) and c in (1,2) and w==2,'Expected PCM16 24/48 kHz audio.')
        n=rate*a['length_ms']//1000
        samples=array('h'); b=f.readframes(n);samples.frombytes(b)
    if sys.byteorder!='little':samples.byteswap()
    out=array('h',[0])*(rate*total*c//1000);markers=[];clips=0
    for t in timeline:
        for evt in t['events']:
            if evt['id']!=a['event']:continue
            at=evt['timeline_ms']*rate//1000
            markers.append({'timeline_ms':evt['timeline_ms'],'sample_index':at})
            for i,x in enumerate(samples):
                q=at*c+i
                if q>=len(out):break
                v=out[q]+round(x*a['gain_pct']/100);clips+=v>32767 or v<-32768;out[q]=max(-32768,min(32767,v))
    peak=max(map(abs,out),default=0)
    if sys.byteorder!='little':out.byteswap()
    data=io.BytesIO()
    with wave.open(data,'wb') as f:f.setparams((c,2,rate,0,'NONE','not compressed'));f.writeframes(out.tobytes())
    return data.getvalue(),{'sample_rate':rate,'sample_frames':len(out)//c,'markers':markers,'clipped_samples':clips,'peak':peak}
def run(ws,d):
    need(keys(d,('sizes','cels','frames','tags','choose','keyframes','batch','source_sheet','audio'))
         and pair(d['sizes'],1,512),'Bad animation document.')
    w,h=d['sizes']; sheet=decode(pinned(ws,d['source_sheet'],1024*1024)); art=source(ws,sheet['sheet'])
    from_sheet,_=inspect_sheet(art,markers=sheet['markers'],boxes=sheet['boxes'],trim=True)
    cels=d['cels']
    need(type(cels) is dict and 1<=len(cels)<=24 and all(ident(a) and b in from_sheet for a,b in cels.items()),'Unknown cel source.')
    frames={}
    for v in d['frames']:
        need(keys(v,('id','cel','duration_ms','at','events')) and ident(v['id']) and v['id'] not in frames and v['cel'] in cels
             and integer(v['duration_ms'],10,1000) and v['duration_ms']%10==0 and pair(v['at'],-512,512)
             and type(v['events']) is list and len(v['events'])<=8,'Bad raster frame.')
        for e in v['events']:
            need(keys(e,('id','offset_ms')) and ident(e['id']) and integer(e['offset_ms'],0,v['duration_ms']-1),'Bad frame event.')
        frames[v['id']]=dict(v)
    need(2<=len(frames)<=32 and type(d['batch']) is list and len(d['batch'])<=16,'Invalid frame count/batch.')
    for b in d['batch']:
        need(keys(b,('frames','duration_delta_ms','offset')) and type(b['frames']) is list and b['frames'] and
             len(set(b['frames']))==len(b['frames']) and all(k in frames for k in b['frames'])
             and integer(b['duration_delta_ms'],-500,500) and b['duration_delta_ms']%10==0 and pair(b['offset'],-128,128),'Invalid batch change.')
        for k in b['frames']:
            fr=frames[k];time=fr['duration_ms']+b['duration_delta_ms']
            need(integer(time,10,1000) and all(e['offset_ms']<time for e in fr['events']),'Batch would invalidate events or timing.')
            fr['duration_ms']=time
            fr['at']=[u+v for u,v in zip(fr['at'],b['offset'])]
    tags=d['tags'];need(type(tags) is dict and 1<=len(tags)<=12 and d['choose'] in tags,'Missing animation tag.')
    for k,t in tags.items():
        need(ident(k) and keys(t,('frames','mode','repeat')) and t['mode'] in ('once','loop','ping-pong')
             and type(t['frames']) is list and 2<=len(t['frames'])<=24 and all(k in frames for k in t['frames'])
             and integer(t['repeat'],1,3) and (t['mode']!='once' or t['repeat']==1),'Bad animation tag.')
    tag=tags[d['choose']];ids=tag['frames'];orders=(ids+ids[-2:0:-1] if tag['mode']=='ping-pong' else ids)*tag['repeat']
    need(len(orders)<=48 and len(orders)*w*h<=9_000_000,'Export frame pixel budget exceeded.')
    keys_=d['keyframes'];need(type(keys_) is list and 2<=len(keys_)<=16,'Invalid position keyframes.')
    prev=-1
    for q in keys_:
        need(keys(q,('ms','at','curve')) and integer(q['ms'],prev+1,60000) and pair(q['at'],-128,128)
             and q['curve'] in ('hold','linear','smoothstep'),'Invalid or non-increasing keyframe.');prev=q['ms']
    def key_at(t):
        if t<keys_[0]['ms']:return keys_[0]['at']
        for a,b in zip(keys_,keys_[1:]):
            if t<b['ms']:
                u=(t-a['ms'])/(b['ms']-a['ms'])
                if a['curve']=='hold':u=0
                elif a['curve']=='smoothstep':u=u*u*(3-2*u)
                return [round(x+u*(y-x)) for x,y in zip(a['at'],b['at'])]
        return keys_[-1]['at']
    out=[];line=[];ts=0;source_bytes={k:sha(from_sheet[v].tobytes()) for k,v in cels.items()}
    for id_ in orders:
        fr=frames[id_];sprite=from_sheet[cels[fr['cel']]]
        x,y=[a+b for a,b in zip(fr['at'],key_at(ts))]
        need(x>=0 and y>=0 and x+sprite.width<=w and y+sprite.height<=h,'Cel exceeds safe frame extent; do not silently crop.')
        plate=Image.new('RGBA',(w,h));plate.alpha_composite(sprite,(x,y));out.append(plate)
        line.append({'frame':id_,'linked_cel':fr['cel'],'source_rgba_sha256':source_bytes[fr['cel']],
                     'at':[x,y],'start_ms':ts,'duration_ms':fr['duration_ms'],
                     'events':[{**e,'timeline_ms':e['offset_ms']+ts} for e in fr['events']],
                     'rgba_sha256':sha(plate.tobytes())})
        ts+=fr['duration_ms']
    ms=[f['duration_ms'] for f in line]
    a=apng(out,ms);g=gif(out,ms)
    tat,tgt=media_timing(a),media_timing(g)
    need(sum(k['duration_ms'] for k in tat)==sum(k['duration_ms'] for k in tgt)==ts,'Encoders changed animation duration.')
    groups=[]
    for x in line:
        if groups and groups[-1]['rgba_sha256']==x['rgba_sha256']:groups[-1]['duration_ms']+=x['duration_ms']
        else:groups.append({'duration_ms':x['duration_ms'],'rgba_sha256':x['rgba_sha256']})
    need(tat==groups,'APNG changed source pixels or frame timing.')
    per=4;sheet=Image.new('RGBA',(per*w,((len(out)+per-1)//per)*h))
    for i,x in enumerate(out):sheet.paste(x,((i%per)*w,(i//per)*h))
    sound,clock=mix(ws,d['audio'],line,ts)
    r={'schema':'mossrail.raster-animation/v1','tag':d['choose'],'mode':tag['mode'],'total_ms':ts,
        'timeline':line,'unique_linked_cels':len({f['linked_cel'] for f in line}),'keyframes':keys_,
        'spritesheet_rects':[[i%per*w,i//per*h,w,h] for i in range(len(out))],
        'apng_frames':tat,'gif_frames':tgt,'audio':clock}
    return r,{'animation.apng':a,'animation.gif':g,'spritesheet.png':png(sheet),'onion.png':png(onion(out[1],out[0],out[2] if len(out)>2 else None)),
              'cues.wav':sound,'editable-timeline.json':encode(d)}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',required=True);p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as ws:r,files=run(ws,decode(ws.read(a.job,128*1024)[0]))
        if not a.zip:sys.stdout.buffer.write(encode(r));return 0
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
            for n,v in sorted({**files,'report.json':encode(r)}.items()):z.writestr(n,v)
        sys.stdout.buffer.write(b.getvalue());return 0
    except (Fault,OSError,TypeError,ValueError,KeyError,wave.Error) as e:p.exit(2,encode(e.data if isinstance(e,Fault) else {'error':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
