"""Pixel-preserving sprite interoperability and technical geometry authoring."""
import hashlib
import io
from pathlib import PurePosixPath
import re

from mossrail_document import decode, encode, fail
from mossrail_access_policy import identifier

HEX=re.compile(r'[0-9a-f]{64}\Z')
SCHEMA='mossrail.sprite-workflow/v1'
FIELDS={'schema','sha256','origin','author','license','columns','slices'}
ORIGINS={'authored','generated','licensed','user-supplied','derived','existing'}

def need(ok,msg,code='MR_ART_WORKFLOW'):
    if not ok:
        fail(code,msg)
def digest(b):
    return hashlib.sha256(b).hexdigest()
def visible(s):
    return type(s) is str and 1<=len(s)<=160 and all(c.isprintable() for c in s)
def bounded_int(x,a,b):
    return type(x) is int and a<=x<=b

def sprites(workspace,sheet,plan,format):
    from mossrail_art_atlas import atlas,verify
    from mossrail_art_aseprite import export_frames,parse_frames
    from mossrail_art_ora import pack,unpack
    from PIL import Image
    source=workspace.read(sheet,8*1024*1024)[0]
    p=decode(workspace.read(plan,128*1024)[0])
    need(type(p) is dict and p.keys()==FIELDS and p['schema']==SCHEMA and type(p['sha256']) is str and
         HEX.fullmatch(p['sha256']) is not None and type(p['origin']) is str and p['origin'] in ORIGINS
         and visible(p['author']) and visible(p['license']) and bounded_int(p['columns'],1,32)
         and type(p['slices']) is list and 1<=len(p['slices'])<=32,'Expected exact sprite workflow envelope.')
    need(digest(source)==p['sha256'],'Original sprite bytes do not match the declared SHA-256.','MR_ART_SOURCE_PIN')
    result=atlas(source,p['slices'],p['columns'])
    built=result['png']
    size=result['size'];records=result['records']
    ase=export_frames(records,size,'atlas.png')
    received=parse_frames(ase,size)
    need([{k:r[k] for k in ('id','x','y','w','h','duration')} for r in records]==received,
         'Aseprite frame interchange failed its roundtrip.','MR_ART_ASEPRITE')
    verification=verify(built,records,source,p['slices'])
    layers=[];colliders={}
    with Image.open(io.BytesIO(built),formats=['PNG']) as im:
        rgba=im.convert('RGBA')
        for r in records:
            x,y,w,h=(r[k] for k in ('x','y','w','h'))
            layer=rgba.crop((x,y,x+w,y+h))
            output=io.BytesIO()
            layer.save(output,format='PNG')
            layers.append({'name':r['id'],'x':x,'y':y,'png':output.getvalue()})
            colliders[r['id']]=layer.getchannel('A').getbbox()
    ora=pack(*size,layers)
    reopened=unpack(ora)
    need(reopened['layers']==layers and [reopened['width'],reopened['height']]==list(size),
         'OpenRaster failed to preserve layers.','MR_ART_ORA')
    if format=='png':
        return built
    if format=='ora':
        return ora
    if format=='aseprite':
        return encode(ase)
    return encode({'schema':'mossrail.sprite-workflow-report/v1','size':list(size),'records':records,
                   'verification':verification,'aseprite':ase,'collider_bounds':colliders,
                   'ora_sha256':digest(ora),'png_sha256':digest(built),
                   'provenance':{k:p[k] for k in ('sha256','origin','author','license')}})

def inspect_ora(workspace,file,layer=None):
    from mossrail_art_ora import unpack
    report=unpack(workspace.read(file,16*1024*1024)[0])
    if layer is not None:
        found=[row['png'] for row in report['layers'] if row['name']==layer]
        need(len(found)==1,'Expected an unambiguous layer name.','MR_ART_ORA')
        return found[0]
    return encode({'schema':'mossrail.openraster-report/v1','width':report['width'],'height':report['height'],
                   'layers':[{k:row[k] for k in ('name','x','y')}|{'bytes':len(row['png']),'sha256':digest(row['png'])}
                             for row in report['layers']]})

def inspect_aseprite(workspace,file,sheet):
    from PIL import Image
    from mossrail_art_aseprite import parse_frames
    source=workspace.read(sheet,8*1024*1024)[0]
    with Image.open(io.BytesIO(source),formats=['PNG']) as img:
        need(img.width*img.height<=3*1024*1024,'Atlas exceeds the inspection dimension budget.')
        info=decode(workspace.read(file,512*1024)[0])
        records=parse_frames(info,img.size)
    return encode({'schema':'mossrail.aseprite-atlas-report/v1','sheet_sha256':digest(source),
                   'records':records})

def mesh(workspace,recipe,texture=None,lightmap=None):
    from mossrail_art_blender import build
    from mossrail_art_atlas import image
    result=build(decode(workspace.read(recipe,32*1024)[0]))
    if texture is not None:
        raw=workspace.read(texture,8*1024*1024)[0]
        source=image(raw)
        result['texture_sha256']=digest(raw)
        for row in result['baked']:
            u,v=row['uv']
            x=max(0,min(source.width-1,int(u*source.width)))
            y=max(0,min(source.height-1,int((1-v)*source.height)))
            row['texture_rgba']=list(source.getpixel((x,y)))
    if lightmap is not None:
        raw=workspace.read(lightmap,2*1024*1024)[0]
        bake=decode(raw)
        need(type(bake) is dict and bake.get('schema')=='mossrail.lightmap/v1' and type(bake.get('receivers')) is list
             and 1<=len(bake['receivers'])<=256,'Invalid local lighting bake.')
        receivers=bake['receivers']
        def vector(v,lo,hi):
            return type(v) is list and len(v)==3 and all(type(n) in (int,float) and lo<=n<=hi for n in v)
        need(all(type(r) is dict and identifier(r.get('id')) and vector(r.get('pos'),-10000,10000)
                 and vector(r.get('linear_rgb'),0,100000) for r in receivers),'Invalid baked receiver.')
        result['lightmap_sha256']=digest(raw)
        for row in result['baked']:
            probe=min(receivers,key=lambda r:(sum((x-y)**2 for x,y in zip(row['position'],r['pos'])),r['id']))
            row['light_probe']=probe['id']
            row['baked_linear_rgb']=probe['linear_rgb']
    return encode(result)
