"""Aseprite JSON Hash exchange for untrimmed/unrotated frames."""
import re
from mossrail_document import Fault

FRAME={'x','y','w','h'}

def need(ok):
    if not ok:
        raise Fault('MR_ART_ASEPRITE','Invalid or unsupported Aseprite atlas JSON.')
def name(s):
    return type(s) is str and 1<=len(s)<=160 and s not in ('.','..') and all(
        c.isprintable() and c not in '/\\:' for c in s)
def size(p):
    if type(p) is dict:
        need(p.keys()=={'w','h'})
        p=(p['w'],p['h'])
    need(type(p) in (list,tuple) and len(p)==2 and all(type(v) is int and 1<=v<=4096 for v in p))
    return tuple(p)
def image(n):
    return name(n) and re.fullmatch(r'[^.].*\.(png|webp|bmp|jpg|jpeg)',n,re.I) is not None
def bounds(row,shape):
    need(type(row) is dict and row.keys()==FRAME and all(type(v) is int for v in row.values()))
    x,y,w,h=(row[k] for k in ('x','y','w','h'))
    need(0<=x and 0<=y and w>0 and h>0 and x+w<=shape[0] and y+h<=shape[1])
    return x,y,w,h
def duration(x):
    return type(x) is int and 1<=x<=60000
def export_frames(records,sheet_size,sheet_name):
    dims=size(sheet_size)
    need(image(sheet_name) and type(records) is list and 1<=len(records)<=128)
    entries={}
    for r in records:
        need(type(r) is dict and r.keys()==FRAME|{'id','duration'} and name(r['id']) and r['id'] not in entries
             and duration(r['duration']))
        p={k:r[k] for k in ('x','y','w','h')}
        _,_,w,h=bounds(p,dims)
        entries[r['id']]={'frame':p,'rotated':False,'trimmed':False,
                          'spriteSourceSize':{'x':0,'y':0,'w':w,'h':h},'sourceSize':{'w':w,'h':h},
                          'duration':r['duration']}
    return {'frames':entries,'meta':{'app':'Mossrail','image':sheet_name,'format':'RGBA8888',
                                    'size':{'w':dims[0],'h':dims[1]},'scale':'1'}}
def parse_frames(doc,sheet_size):
    dims=size(sheet_size)
    need(type(doc) is dict and type(doc.get('frames')) is dict and type(doc.get('meta')) is dict)
    meta,frames=doc['meta'],doc['frames']
    need(1<=len(frames)<=128 and image(meta.get('image')) and size(meta.get('size'))==dims
         and meta.get('scale','1') in ('1',1))
    tags=meta.get('frameTags',[])
    need(type(tags) is list and len(tags)<=128)
    seen=set()
    for tag in tags:
        need(type(tag) is dict and name(tag.get('name')) and tag['name'] not in seen
             and type(tag.get('from')) is int and type(tag.get('to')) is int and 0<=tag['from']<=tag['to']<len(frames)
             and tag.get('direction') in ('forward','reverse','pingpong','pingpong_reverse'))
        seen.add(tag['name'])
    result=[]
    for n,r in frames.items():
        need(name(n) and type(r) is dict and r.get('rotated') is False and r.get('trimmed') is False
             and duration(r.get('duration')))
        x,y,w,h=bounds(r.get('frame'),dims)
        need(size(r.get('sourceSize'))==(w,h) and bounds(r.get('spriteSourceSize'),(w,h))==(0,0,w,h))
        result.append({'id':n,'x':x,'y':y,'w':w,'h':h,'duration':r['duration']})
    return result
