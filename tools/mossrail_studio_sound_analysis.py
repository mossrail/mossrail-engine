"""Bounded deterministic numeric evidence for PCM16 Studio Grade sound."""

from array import array
import cmath
import hashlib
import io
import math
import struct
import sys
import wave

from mossrail_document import fail

MAX_WAV = 16 * 1024 * 1024


def _need(ok, message):
    if not ok:
        fail("MR_STUDIO_SOUND_ANALYSIS", message)


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _decode(raw):
    _need(type(raw) is bytes and 44 <= len(raw) <= MAX_WAV and raw[:4] == b"RIFF"
          and raw[8:12] == b"WAVE" and len(raw) == struct.unpack_from("<I",raw,4)[0]+8,
          "Expected one bounded little-endian RIFF/WAVE payload.")
    try:
        with wave.open(io.BytesIO(raw),"rb") as fp:
            rate, channels, frames = fp.getframerate(), fp.getnchannels(), fp.getnframes()
            _need(fp.getcomptype()=="NONE" and fp.getsampwidth()==2 and channels in (1,2)
                  and 8000 <= rate <= 192000 and 0 < frames <= 2_000_000,
                  "Expected bounded mono or stereo PCM16.")
            pcm = fp.readframes(frames)
    except (wave.Error, EOFError, struct.error, OSError) as exc:
        fail("MR_STUDIO_SOUND_ANALYSIS","Invalid WAVE payload.", detail=type(exc).__name__)
    _need(len(pcm)==frames*channels*2, "Truncated PCM sample data.")
    values=array("h")
    values.frombytes(pcm)
    if sys.byteorder != "little":
        values.byteswap()
    _need(values.itemsize==2,"Host cannot represent 16-bit PCM samples.")
    return rate, channels, frames, pcm, values


def _fft(values):
    n=len(values)
    out=list(values)
    j=0
    for i in range(1,n):
        bit=n>>1
        while j&bit:
            j^=bit
            bit>>=1
        j^=bit
        if i<j:
            out[i],out[j]=out[j],out[i]
    size=2
    while size<=n:
        step=cmath.exp(-2j*math.pi/size)
        half=size//2
        for base in range(0,n,size):
            multiplier=1
            for i in range(base,base+half):
                e=out[i]
                o=multiplier*out[i+half]
                out[i],out[i+half]=e+o,e-o
                multiplier*=step
        size*=2
    return out


def _power(values, channels, start, taper):
    size=len(taper)
    power=[0.0]*(size//2+1)
    for channel in range(channels):
        available=values[start*channels+channel:(start+size)*channels:channels]
        spectrum=_fft([sample*taper[i]/32768 for i,sample in enumerate(available)]
                      +[0.0]*(size-len(available)))
        for i,z in enumerate(spectrum[:len(power)]):
            power[i]+=(z.real*z.real+z.imag*z.imag)/(size*size*channels)
    return power


def _peaks(power, rate, size, limit=5):
    # Deliberately exclude DC and report local maxima, not neighboring bins
    # of the same broad Hann lobe. Bin spacing bounds frequency precision.
    neighbors=[i for i in range(1,len(power))
               if power[i]>0 and power[i]>=power[i-1]
               and (i==len(power)-1 or power[i]>power[i+1])]
    return [{"bin":i,"hz":i*rate/size,"power":power[i]}
            for i in sorted(neighbors,key=lambda i:(-power[i],i))[:limit]]


def analyze(raw, *, onset_threshold=256, fft_size=1024, max_windows=64):
    """Inspect exact PCM, threshold onset and band energy, without playback.

    Spectral power sums separately transformed channels (no phase cancellation),
    uses a Hann taper, and samples at most max_windows uniformly across the
    timeline. The optional compact numeric spectrogram lists five local
    spectral maxima per sampled window, not a complete time-frequency array.
    """
    _need(type(onset_threshold) is int and 1 <= onset_threshold <= 32768
          and type(fft_size) is int and 64 <= fft_size <= 4096 and fft_size&(fft_size-1)==0
          and type(max_windows) is int and 0 <= max_windows <= 64, "Invalid audio analysis budget.")
    rate, channels, frames, pcm, values=_decode(raw)
    metrics=[]
    for channel in range(channels):
        stats={"peak":0,"clipped":0,"energy":0,"onset_frame":None}
        for frame,sample in enumerate(values[channel::channels]):
            absolute=abs(sample)
            stats["peak"]=max(stats["peak"],absolute)
            stats["clipped"]+=sample in (-32768,32767)
            stats["energy"]+=sample*sample
            if stats["onset_frame"] is None and absolute>=onset_threshold:
                stats["onset_frame"]=frame
        onset=stats["onset_frame"]
        stats["onset_ms"]=None if onset is None else onset*1000/rate
        stats["rms"]=math.sqrt(stats["energy"]/frames)
        metrics.append(stats)
    onsets=[row["onset_frame"] for row in metrics if row["onset_frame"] is not None]
    spectrum=[0.0]*(fft_size//2+1)
    windows=[]
    # Analyze at least one window for aggregate spectrum, even when caller
    # chooses not to include any per-window records.
    available=max(1,(frames+fft_size-1)//fft_size)
    n=min(available,max(1,max_windows))
    taper=[.5-.5*math.cos(2*math.pi*i/(fft_size-1)) for i in range(fft_size)]
    final_start=max(0,frames-fft_size)
    for i in range(n):
        start=final_start*i//(n-1) if n>1 else 0
        power=_power(values,channels,start,taper)
        spectrum=[x+y/n for x,y in zip(spectrum,power)]
        if max_windows:
            # Numeric compact bands with fixed powers of two, from bin 1.
            bands=[]
            first=1
            while first<len(power):
                last=min(len(power),first*2)
                bands.append({"from_hz":first*rate/fft_size,"to_hz":(last-1)*rate/fft_size,
                              "power":sum(power[first:last])})
                first=last
            windows.append({"start_frame":start,"start_ms":start*1000/rate,
                            "peaks":_peaks(power,rate,fft_size),"bands":bands})
    total_energy=sum(row["energy"] for row in metrics)
    return {"wav_sha256":_sha(raw),"pcm_sha256":_sha(pcm),"rate":rate,"channels":channels,
            "frames":frames,"duration_ms":frames*1000/rate,
            "onset_threshold":onset_threshold,"onset_frame":min(onsets,default=None),
            "clipped_samples":sum(row["clipped"] for row in metrics),"channel_metrics":metrics,
            "stereo_energy_balance":(metrics[1]["energy"]-metrics[0]["energy"])/total_energy
                if channels==2 and total_energy else None,
            "spectrum":{"fft_size":fft_size,"bin_hz":rate/fft_size,"windows_analyzed":n,
                        "channel_aggregation":"mean-channel-power","peaks":_peaks(spectrum,rate,fft_size),
                        "spectrogram":windows}}


def compare(left,right):
    """Compare scheduled sample-aligned PCM, not perceived similarity."""
    rate, channels, frames, lpcm, lv=_decode(left)
    rr, rc, rf, rpcm, rv=_decode(right)
    _need((rate,channels,frames)==(rr,rc,rf), "PCM comparison requires identical rate, channels and frames.")
    le=re=dot=square=peak=0
    for a,b in zip(lv,rv):
        le+=a*a
        re+=b*b
        dot+=a*b
        delta=abs(a-b)
        square+=delta*delta
        peak=max(peak,delta)
    exact=lpcm==rpcm
    similarity=(1.0 if exact else max(-1.0,min(1.0,dot/math.sqrt(le*re)))) if le and re else (1.0 if exact else 0.0)
    return {"rate":rate,"channels":channels,"frames":frames,"equal_pcm":exact,
            "left_pcm_sha256":_sha(lpcm),"right_pcm_sha256":_sha(rpcm),
            "correlation":similarity,"sample_rmse":math.sqrt(square/(frames*channels)),"max_sample_error":peak}
