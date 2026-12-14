"""Bounded offline media derivatives and metadata-only ingestion."""
from contextlib import contextmanager
import io
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import wave
from mossrail_document import Fault

AUDIO={'wav':'wav','ogg':'ogg','opus':'ogg','flac':'flac','mp3':'mp3'}
VIDEO={'mp4':'mov','webm':'matroska'}
SECONDS=60

def need(ok,message,code='MR_ASSET_MEDIA'):
    if not ok: raise Fault(code,message)

@contextmanager
def descriptor(raw):
    try:
        fd=os.memfd_create('mossrail-media',os.MFD_CLOEXEC)
    except (AttributeError,OSError):
        raise Fault('MR_ASSET_DEPENDENCY','A Linux private media descriptor is required.') from None
    try:
        with os.fdopen(os.dup(fd),'wb') as writer:
            writer.write(raw)
        os.lseek(fd,0,os.SEEK_SET)
        yield fd
    finally:
        os.close(fd)

def tool(path,args,fd,timeout):
    need(Path(path).is_file() and Path('/usr/bin/prlimit').is_file(),
         'Local FFmpeg/FFprobe and prlimit are required.','MR_ASSET_DEPENDENCY')
    try:
        call=subprocess.run(['/usr/bin/prlimit','--as=1073741824','--cpu=8','--',path,*args],
                            stdin=subprocess.DEVNULL,stderr=subprocess.DEVNULL,stdout=subprocess.PIPE,
                            pass_fds=(fd,),timeout=timeout,check=False,
                            env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    except (OSError,subprocess.TimeoutExpired):
        raise Fault('MR_ASSET_MEDIA','Local verifier unavailable or deadline exceeded.') from None
    need(call.returncode==0 and len(call.stdout)<=16*1024**2,'Media rejected or output exceeds its bounds.')
    return call.stdout

def inspect_video(ext,meta):
    streams=meta.get('streams')
    need(type(streams) is list and len(streams)==1,'Expected one primary video stream.')
    stream=streams[0]
    w,h=stream.get('width'),stream.get('height')
    need(type(w) is int and type(h) is int and 1<=w<=4096 and 1<=h<=4096 and w*h<=8388608,
         'Video dimensions exceed their bounds.')
    try:
        secs=float(meta['format']['duration'])
    except (KeyError,TypeError,ValueError):
        secs=0
    need(math.isfinite(secs) and 0<secs<=SECONDS,'Video length unknown or above 60 seconds.')
    need(('mov' if ext=='mp4' else 'webm') in meta.get('format',{}).get('format_name','').split(','),
         'Unsupported video container.')
    return {'kind':'video','width':w,'height':h,'duration_ms':round(secs*1000),
            'codec':stream.get('codec_name','unknown'),'validated':'container-metadata-only'}

def inspect_font(raw,ext):
    need(raw[:4]==(b'OTTO' if ext=='otf' else b'\x00\x01\x00\x00') and len(raw)>=12,
         'Font signature does not match its declared format.')
    n=int.from_bytes(raw[4:6],'big')
    need(1<=n<=128 and len(raw)>=12+16*n,'Invalid font table directory.')
    tags=set()
    for i in range(n):
        tag,_,offset,size=struct.unpack_from('>4sIII',raw,12+16*i)
        need(tag not in tags and offset>=12+16*n and offset+size<=len(raw),'Font table outside source.')
        tags.add(tag)
    try:
        from fontTools.ttLib import TTFont
    except ImportError:
        raise Fault('MR_ASSET_DEPENDENCY','FontTools is required for SFNT metadata.') from None
    try:
        with TTFont(io.BytesIO(raw),lazy=True) as font:
            glyphs=font['maxp'].numGlyphs
            units=font['head'].unitsPerEm
    except Exception:
        raise Fault('MR_ASSET_MEDIA','Font structure did not pass validation.') from None
    need(1<=glyphs<=65535 and 16<=units<=16384,'Invalid glyph count or units.')
    return {'kind':'font','format':ext,'glyphs':glyphs,'units_per_em':units,'validated':'table-directory-and-metrics'}

def build(raw,ext,profile):
    need(type(raw) is bytes and 0<len(raw)<=8*1024**2 and ext in (*AUDIO,*VIDEO,'ttf','otf'),
         'Unsupported or oversized media.')
    if ext in ('ttf','otf'):
        return {ext:raw},inspect_font(raw,ext)
    rate=profile['audio_rate']
    video=ext in VIDEO
    fmt=(VIDEO if video else AUDIO)[ext]
    with descriptor(raw) as fd:
        source=f'/proc/self/fd/{fd}'
        common=['-v','error','-max_alloc','67108864','-protocol_whitelist','file',
                '-max_streams','16','-probesize','8388608','-analyzeduration','2000000','-f',fmt]
        if ext=='mp4':
            common+=['-enable_drefs','0','-use_absolute_path','0']
        entries='stream=codec_name,width,height:format=format_name,duration' if video else 'stream=codec_name,channels,sample_rate'
        probe=tool('/usr/bin/ffprobe',[*common,'-select_streams','v:0' if video else 'a:0',
                                     '-show_entries',entries,'-of','json',source],fd,10)
        need(len(probe)<=16384,'Media metadata exceeds its bounds.')
        try:
            meta=json.loads(probe)
        except (UnicodeError,ValueError):
            raise Fault('MR_ASSET_MEDIA','Invalid media metadata.') from None
        if video:
            return {ext:raw},inspect_video(ext,meta)
        chosen=meta.get('streams',[])
        need(len(chosen)==1 and type(chosen[0].get('channels')) is int and
             1<=chosen[0]['channels']<=8,'Expected an audio stream with 1–8 channels.')
        channels=min(2,chosen[0]['channels'])
        pcm=tool('/usr/bin/ffmpeg',['-nostdin','-xerror',*common,'-threads','1','-i',source,
                 '-map','0:a:0','-vn','-sn','-dn','-map_metadata','-1','-t','60.01','-ac',str(channels),
                 '-ar',str(rate),'-c:a','pcm_s16le','-f','s16le','pipe:1'],fd,12)
    samples=len(pcm)//(2*channels)
    need(len(pcm)%(2*channels)==0 and 0<samples<=SECONDS*rate,'Decoded audio exceeds the sample budget.')
    out=io.BytesIO()
    with wave.open(out,'wb') as writer:
        writer.setparams((channels,2,rate,samples,'NONE','not compressed'))
        writer.writeframes(pcm)
    return {'wav':out.getvalue()},{'kind':'audio','rate':rate,'channels':channels,'samples':samples,
           'duration_ms':round(1000*samples/rate),'source_codec':chosen[0].get('codec_name','unknown'),
           'normalized':'wav-pcm16'}
