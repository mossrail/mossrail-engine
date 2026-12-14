"""Byte-pinned PCM16 WAV streaming and deterministic procedural source voices."""
from array import array
from collections import OrderedDict
from contextlib import ExitStack
import hashlib
import math
import os
from pathlib import Path
import re
import struct
import sys

from asset_inventory import InventoryError, descend, file_fd, project_root, snapshot
from mossrail_document import Fault
from scene_dependencies import ref_path

SCHEMA = "MR_AUDIO_SCHEMA"
MEDIA = "MR_AUDIO_MEDIA"
CHUNK_FRAMES = 2048
CACHE_CHUNKS = 4
HASH_BLOCK = 64 * 1024
MAX_FILE = 16 * 1024 * 1024
MAX_BANK_BYTES = 64 * 1024 * 1024
MAX_VOICES = 64
MAX_WAV_CHUNKS = 128
DIGEST = re.compile(r"[a-f0-9]{64}")
WAVES = ("sine","square","triangle","noise")


def need(ok,code,message):
    if not ok:
        raise Fault(code,message)


def integer(value,low,high):
    return type(value) is int and low <= value <= high


def number(value,low,high):
    return type(value) in (float,int) and low <= value <= high


def sample_position(value,length):
    need(type(value) in (int,float) and (type(value) is int or math.isfinite(value)),
         SCHEMA,"Audio sample position must be finite numeric data.")
    return 0 <= value < length


def mix32(value):
    value &= 0xFFFFFFFF
    value = ((value ^ (value >> 16)) * 0x7FEB352D) & 0xFFFFFFFF
    value = ((value ^ (value >> 15)) * 0x846CA68B) & 0xFFFFFFFF
    return value ^ (value >> 16)


def checked_read(fd,size,offset):
    try:
        data=os.pread(fd,size,offset)
    except OSError:
        raise Fault(MEDIA,"Could not read a verified PCM source.") from None
    need(len(data)==size,MEDIA,"PCM source changed or ended during reads.")
    return data


def layout(fd,size):
    need(size>=44,MEDIA,"Expected a complete RIFF/WAVE PCM16 source.")
    header=checked_read(fd,12,0)
    need(header[:4]==b"RIFF" and header[8:]==b"WAVE"
         and int.from_bytes(header[4:8],"little")==size-8,MEDIA,"Invalid RIFF/WAVE source length or signature.")
    offset,chunks,fmt,data=12,0,None,None
    while offset<size:
        chunks+=1
        need(chunks<=MAX_WAV_CHUNKS and offset+8<=size,MEDIA,"Invalid or excessive WAV chunk headers.")
        key,amount=struct.unpack("<4sI",checked_read(fd,8,offset))
        begin=offset+8
        following=begin+amount+(amount&1)
        need(following<=size,MEDIA,"A WAV chunk exceeds its authenticated container.")
        if key==b"fmt ":
            need(fmt is None and amount in (16,18),MEDIA,"Unsupported WAV format chunk.")
            value=checked_read(fd,amount,begin)
            encoding,channels,rate,byte_rate,align,bits=struct.unpack_from("<HHIIHH",value)
            need(encoding==1 and channels in (1,2) and 8000<=rate<=192000 and bits==16
                 and align==channels*2 and byte_rate==rate*align and (amount==16 or value[16:]==b"\0\0"),
                 MEDIA,"Expected mono or stereo PCM16 WAV from 8–192 kHz.")
            fmt=(channels,rate,align)
        elif key==b"data":
            need(fmt is not None and data is None and amount>0 and amount%fmt[2]==0,MEDIA,
                 "Expected one frame-aligned, nonempty PCM data chunk.")
            data=(begin,amount//fmt[2])
        offset=following
    need(fmt is not None and data is not None,MEDIA,"WAV format or PCM data chunk is absent.")
    return (*fmt,*data)


class Tone:
    def __init__(self,source,rate):
        duration=source.get("duration_ms")
        frequency=source.get("frequency",440)
        wave=source.get("wave","sine")
        seed=source.get("seed",0)
        need(integer(duration,1,12_000) and number(frequency,1,rate/2)
             and type(wave) is str and wave in WAVES and integer(seed,0,0xFFFFFFFF),
             SCHEMA,"Invalid procedural audio frequency, duration, wave or seed.")
        self.rate=rate
        self.length=duration*rate//1000
        self._wave=wave
        self._frequency=frequency
        self._seed=seed

    def sample(self,position):
        if not sample_position(position,self.length):
            return 0.0
        if self._wave=="noise":
            index=math.floor(position)
            phase=position-index
            def jitter(i):
                return mix32(self._seed+i*0x9E3779B9)/2147483648.0-1.0
            a=jitter(index)
            return a+(jitter(min(index+1,self.length-1))-a)*phase if phase else a
        phase=(position*self._frequency/self.rate)%1.0
        if self._wave=="sine":
            return math.sin(math.tau*phase)
        if self._wave=="square":
            return 1.0 if phase<.5 else -1.0
        return 1.0-4.0*abs(phase-.5)

    def stats(self):
        return {"kind":"tone","rate":self.rate,"length":self.length,"channels":1,"sha256":None,
                "verified_bytes":0,"chunk_frames":0,"chunks_read":0,"chunk_hits":0,"cached_chunks":0}


class Wave:
    def __init__(self,fd,info,details,digest):
        self._fd=fd
        self._stamp=snapshot(info)
        self._size=info.st_size
        self.channels,self.rate,self._align,self._offset,self.length=details
        self._digest=digest
        self._cache=OrderedDict()
        self._reads=self._hits=0

    def _check(self):
        try:
            need(self._fd is not None and snapshot(os.fstat(self._fd))==self._stamp,MEDIA,
                 "A PCM source changed or its bank was closed.")
        except OSError:
            raise Fault(MEDIA,"A verified PCM source is no longer readable.") from None

    def _frame(self,index):
        key,offset=divmod(index,CHUNK_FRAMES)
        if key in self._cache:
            self._hits+=1
            values=self._cache[key]
            self._cache.move_to_end(key)
        else:
            self._check()
            first=key*CHUNK_FRAMES
            count=min(CHUNK_FRAMES,self.length-first)
            data=checked_read(self._fd,count*self._align,self._offset+first*self._align)
            self._check()
            values=array("h")
            values.frombytes(data)
            if sys.byteorder!="little":
                values.byteswap()
            self._cache[key]=values
            self._reads+=1
            if len(self._cache)>CACHE_CHUNKS:
                self._cache.popitem(last=False)
        index=offset*self.channels
        if self.channels==1:
            return values[index]/32768.0
        return (values[index]+values[index+1])/65536.0

    def sample(self,position):
        need(self._fd is not None,MEDIA,"The PCM source bank is closed.")
        if not sample_position(position,self.length):
            return 0.0
        index=math.floor(position)
        fraction=position-index
        first=self._frame(index)
        if not fraction or index+1==self.length:
            return first
        return first+(self._frame(index+1)-first)*fraction

    def stats(self):
        if self._fd is not None:
            self._check()
        return {"kind":"wav","rate":self.rate,"length":self.length,"channels":self.channels,
                "sha256":self._digest,"verified_bytes":self._size,"chunk_frames":CHUNK_FRAMES,
                "chunks_read":self._reads,"chunk_hits":self._hits,"cached_chunks":len(self._cache)}

    def _close(self):
        self._fd=None
        self._cache.clear()


class AudioBank:
    """Scoped local source descriptors, with no PCM persisted by the bank."""

    def __init__(self,media_root,rate):
        need(integer(rate,8000,192000),SCHEMA,"Invalid audio bank sampling rate.")
        self.rate=rate
        self._root_path=Path(media_root)
        self._scope=None
        self._directory=None
        self._voices=0
        self._verified_total=0

    def __enter__(self):
        need(self._scope is None,SCHEMA,"An audio bank cannot be entered twice while open.")
        stack=ExitStack()
        try:
            self._directory=stack.enter_context(project_root(self._root_path))
        except (OSError,InventoryError):
            stack.close()
            raise Fault(MEDIA,"Could not open a real local audio media root.") from None
        self._scope=stack
        self._voices=self._verified_total=0
        return self

    def __exit__(self,kind,error,trace):
        stack,self._scope=self._scope,None
        self._directory=None
        try:
            if stack is not None:
                stack.close()
        except (OSError,InventoryError):
            raise Fault(MEDIA,"A verified PCM source changed before the audio bank closed.") from None

    def open_voice(self,source):
        need(self._scope is not None and self._voices<MAX_VOICES,SCHEMA,
             "Audio bank is closed or exceeded its voice budget.")
        need(type(source) is dict and source.get("kind") in ("tone","wav"),SCHEMA,
             "Expected a procedural tone or local WAV source.")
        if source["kind"]=="tone":
            result=Tone(source,self.rate)
            self._voices+=1
            return result
        path,digest=source.get("path"),source.get("sha256")
        need(type(path) is str and path.lower().endswith(".wav") and type(digest) is str
             and DIGEST.fullmatch(digest) is not None,SCHEMA,"Expected a relative .wav source and SHA-256 pin.")
        try:
            parts=ref_path(path)
            with ExitStack() as scope:
                parent=scope.enter_context(descend(self._directory,parts[:-1]))
                fd,info=scope.enter_context(file_fd(parent,parts[-1]))
                size=info.st_size
                need(0<size<=MAX_FILE and self._verified_total+size<=MAX_BANK_BYTES,MEDIA,
                     "PCM source exceeds this audio bank's byte budget.")
                hasher=hashlib.sha256()
                for offset in range(0,size,HASH_BLOCK):
                    hasher.update(checked_read(fd,min(HASH_BLOCK,size-offset),offset))
                need(hasher.hexdigest()==digest and snapshot(os.fstat(fd))==snapshot(info),MEDIA,
                     "PCM source does not match its reviewed SHA-256 pin.")
                result=Wave(fd,info,layout(fd,size),digest)
                result._check()
                scope.callback(result._close)
                self._scope.enter_context(scope.pop_all())
        except (OSError,InventoryError):
            raise Fault(MEDIA,"Could not open an ordinary, pinned workspace PCM source.") from None
        self._voices+=1
        self._verified_total+=size
        return result
