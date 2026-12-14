"""Chunked exact frame JSON with bounded verification and selective access."""
import base64
import hashlib
import json
import re
import zlib
from mossrail_document import Fault,decode

SCHEMA='mossrail.anim3d-stream/v1'
BLOCK=2*1024*1024
TOTAL=24*1024*1024
HEX=re.compile('[0-9a-f]{64}')

def need(ok,msg):
    if not ok:
        raise Fault('MR_ANIM3D_STREAM',msg)
def integer(x,a,b):
    return type(x) is int and a<=x<=b
def canonical(frames):
    try:
        b=json.dumps(frames,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    except (ValueError,TypeError,RecursionError):
        raise Fault('MR_ANIM3D_STREAM','Invalid frame JSON.') from None
    need(len(b)<=BLOCK,'Frame block exceeds decoded byte budget.')
    return b

def pack(frames,block_size=8):
    need(type(frames) is list and 1<=len(frames)<=1200 and integer(block_size,1,64)
         and all(type(f) is dict for f in frames),'Invalid frame list or block size.')
    blocks=[];used=0
    for i in range(0,len(frames),block_size):
        group=frames[i:i+block_size];raw=canonical(group);used+=len(raw)
        need(used<=TOTAL,'Frame payload exceeds decoded budget.')
        z=zlib.compress(raw,9)
        blocks.append({'first':i,'count':len(group),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),
                       'b64':base64.b64encode(z).decode('ascii')})
    return {'schema':SCHEMA,'frame_count':len(frames),'blocks':blocks}

def unpack(doc,first=0,count=None):
    need(type(doc) is dict and doc.keys()=={'schema','frame_count','blocks'} and doc['schema']==SCHEMA
         and integer(doc['frame_count'],1,1200) and type(doc['blocks']) is list
         and 1<=len(doc['blocks'])<=doc['frame_count'],'Invalid frame stream manifest.')
    total=doc['frame_count'];blocks=doc['blocks']
    need(integer(first,0,total),'Frame range starts outside stream.')
    count=total-first if count is None else count
    need(integer(count,0,total-first),'Frame range exceeds stream.')
    at=used=encoded=0
    for block in blocks:
        need(type(block) is dict and block.keys()=={'first','count','bytes','sha256','b64'}
             and integer(block['first'],at,at) and integer(block['count'],1,64)
             and integer(block['bytes'],4,BLOCK) and type(block['sha256']) is str and HEX.fullmatch(block['sha256'])
             and type(block['b64']) is str and 4<=len(block['b64'])<=(BLOCK+2048)*4//3+4,
             'Invalid block descriptor or order.')
        at+=block['count'];used+=block['bytes'];encoded+=len(block['b64'])
        need(at<=total and used<=TOTAL and encoded<=2*TOTAL,'Frame manifest exceeds its budget.')
    need(at==total,'Frame manifest is missing frames.')
    out=[];end=first+count
    for block in blocks:
        pos=block['first'];length=block['count']
        if not count or pos>=end or pos+length<=first:
            continue
        try:
            raw=base64.b64decode(block['b64'],validate=True)
            stream=zlib.decompressobj()
            data=stream.decompress(raw,block['bytes']+1)
            need(stream.eof and not stream.unconsumed_tail and not stream.unused_data and len(data)==block['bytes']
                 and hashlib.sha256(data).hexdigest()==block['sha256'],'Frame block digest or length differs.')
            frames=decode(data)
            need(type(frames) is list and len(frames)==length and all(type(f) is dict for f in frames)
                 and canonical(frames)==data,'Invalid canonical frame block.')
        except (ValueError,UnicodeError,zlib.error):
            raise Fault('MR_ANIM3D_STREAM','Cannot decode a bounded frame block.') from None
        out.extend(frames[max(0,first-pos):min(length,end-pos)])
    need(len(out)==count,'Frame range could not be recovered.')
    return out
