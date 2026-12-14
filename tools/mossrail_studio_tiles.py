"""Shared-coordinate 2D/2.5D terrain build, walk audit and layered render."""
import argparse
import io
import sys
import zipfile
from pathlib import Path

from PIL import Image

from mossrail_art_direction_compare import _decode, _read
from mossrail_document import Workspace, Fault, encode, decode, sha
from mossrail_studio_art_bible import keys, integer, require
from mossrail_studio_tile_walk import walk
from mossrail_studio_tiles_terrain import derive
from mossrail_studio_tiles_composite import import_sheet, compose

ROOT=Path(__file__).resolve().parents[1]
TILE_PARAMS={'roof':(45,37),'canopy':(44,42),'rail':(32,17),'door':(23,29),
             'bridge':(32,25),'ramp':(32,21),'curb':(32,5),'parallax':(278,30)}
N,E,S,W=1,2,4,8


def source(w, pin):
    require(keys(pin,('path','sha256')), 'Expected a pinned PNG.')
    x=_read(w,pin['path'])
    require(sha(x)==pin['sha256'],'PNG bytes do not match the pinned source.')
    return _decode(x,Image)


def stitch(art, rows, tile, offset):
    require(type(offset) is list and len(offset)==2 and all(integer(v,0,4096) for v in offset),'Invalid terrain atlas offset.')
    gw,gh=len(rows[0])*tile,len(rows)*tile
    sx,sy=offset
    require(sx+gw<=art.width and sy+gh<=art.height,'Terrain atlas is smaller than the declared map.')
    out=Image.new('RGBA',(gw,gh))
    for y,row in enumerate(rows):
        for x,_ in enumerate(row):
            tile_art=art.crop((sx+x*tile,sy+y*tile,sx+(x+1)*tile,sy+(y+1)*tile))
            out.paste(tile_art,(x*tile,y*tile))
    expected=art.crop((sx,sy,sx+gw,sy+gh))
    edges=0; bad=0
    # A natural source need not have equal adjacent pixels. A seam is unintended
    # if either sample at the join changes relative to the original native atlas.
    for ys in range(gh):
        for xs in range(tile,gw,tile):
            edges+=1; bad+=tuple(out.getpixel((x,ys)) for x in (xs-1,xs)) != tuple(expected.getpixel((x,ys)) for x in (xs-1,xs))
    for ys in range(tile,gh,tile):
        for xs in range(gw):
            edges+=1; bad+=tuple(out.getpixel((xs,y)) for y in (ys-1,ys)) != tuple(expected.getpixel((xs,y)) for y in (ys-1,ys))
    return out,{'native_atlas_pixel_exact':expected.tobytes()==out.tobytes(),'seam_pairs':edges,'seam_mismatches':bad}


def render(w,d,shots=True):
    require(keys(d,('terrain','avatar','props','tiles','rects','sizes','solid','steps','start','props_at','captures','cameras')),
            'Unexpected tileset job keys.')
    t=d['tiles']
    require(keys(t,('origin','tile','rows','source_offset','materials')) and integer(t['tile'],8,64),
            'Invalid terrain map definition.')
    tile=t['tile']; origin=t['origin']; rows=t['rows']
    terrain=derive(rows,origin,tile,t['materials'])
    gw,gh=len(rows[0])*tile,len(rows)*tile
    require(gw*gh<=256_000,'Preview terrain exceeds budget.')
    art=source(w,d['terrain']); pawn=source(w,d['avatar'])
    require(pawn.height<=2*tile and pawn.width<=tile,'Avatar has the wrong displayed pixel scale.')
    atlas,seams=stitch(art,rows,tile,t['source_offset'])
    sheet=source(w,d['props'])
    width,height=sheet.size
    usable=sheet.crop((0,0,width-width%4,height-height%2))
    raw,props_report=import_sheet(usable,d['rects'])
    props_report['source_size']=[width,height]
    props_report['outer_trim']=[width%4,height%2]
    def tight(im):
        alpha=im.getchannel('A').point(lambda a:255 if a>=48 else 0)
        box=alpha.getbbox()
        require(box is not None,'Prop has no visible silhouette.')
        return im.crop(box)
    require(keys(d['sizes'],TILE_PARAMS) and all(type(s) is list and len(s)==2 and all(integer(v,1,384) for v in s)
            for s in d['sizes'].values()),'Expected native-screen prop sizes.')
    props={k:tight(raw[k]).resize(tuple(size),Image.Resampling.NEAREST) for k,size in d['sizes'].items()}
    props['transition-v']=props['curb'].transpose(Image.Transpose.ROTATE_90)
    props['transition-h']=props['curb']
    corner=props['curb'].crop((0,0,props['curb'].height,props['curb'].height))
    props['transition-dot']=corner
    progress=walk(d['solid'],d['start'],d['steps'])
    base_world=atlas
    require(type(d['captures']) is list and len(d['captures'])<=24 and
            all(integer(k,0,len(progress['trace'])-1) for k in d['captures']),'Invalid trace captures.')
    require(type(d['cameras']) is dict and all(type(k) is str and k.isdecimal() and
            type(v) is list and len(v)==2 and all(integer(x,0,128) for x in v) for k,v in d['cameras'].items()),
            'Camera offsets must be bounded tile world pixels.')
    def center(on):
        return [origin[0]+on[0]*tile+tile//2,origin[1]+on[1]*tile+tile//2]
    def position(on,role,raise_px):
        c=center(on); im=props[role]
        return [c[0]-im.width//2,c[1]-im.height//2-raise_px]
    require(type(d['props_at']) is list and 1<=len(d['props_at'])<=48,'Invalid prop placement list.')
    for q in d['props_at']:
        require(keys(q,('id','role','cell','layer','occludes','height','raise_px','parallax')) and q['role'] in props
                and type(q['cell']) is list and len(q['cell'])==2 and all(integer(k,-8,32) for k in q['cell'])
                and integer(q['raise_px'],-128,128),'Invalid prop placement.')
    require(all(type(v) is int and 0<=v<=64 for v in origin), 'Preview origin needs nonnegative bounded padding.')
    surface={(x,y) for y,row in enumerate(rows) for x,_ in enumerate(row)}
    require(all(type(c) is dict and type(c.get('at')) is list and len(c['at'])==2 and tuple(c['at']) in surface
                for c in d['solid']), 'Collision cells must be on the same terrain lattice.')
    fg={}
    for cell in terrain['cells']:
        x,y=cell['cell'];s=cell['material']
        if not cell.get('edge_mask') and not cell.get('corner_mask'):
            continue
        # Draw only from the first material side to avoid duplicate same-edge sprites.
        if s!=rows[0][0]:
            continue
        lx=origin[0]+x*tile;ly=origin[1]+y*tile
        for flag,(k,dx,dy) in {N:('transition-h',0,0),E:('transition-v',tile-4,0),
                                 S:('transition-h',0,tile-4),W:('transition-v',0,0)}.items():
            if cell.get('edge_mask',0)&flag:
                fg[f'edge-{x}-{y}-{flag}']=(k,lx+dx,ly+dy)
        for flag,(dx,dy) in {N:(tile-4,0),E:(tile-4,tile-4),S:(0,tile-4),W:(0,0)}.items():
            if cell.get('corner_mask',0)&flag:
                fg[f'corner-{x}-{y}-{flag}']=('transition-dot',lx+dx,ly+dy)
    doors={tuple(c['at']):c['door_open'] for c in d['solid'] if 'door_open' in c}
    results={};audits={}
    for i,step in enumerate(progress['trace']):
        op=d['steps'][i]
        if type(op) is dict:doors[tuple(op['door'])]=step['door_open']
        if i not in d['captures']:
            continue
        cam=d['cameras'].get(str(i),[0,0])
        canvas=Image.new('RGBA',(origin[0]+gw,origin[1]+gh),(15,20,29,255))
        canvas.alpha_composite(base_world,(origin[0]-cam[0],origin[1]-cam[1]))
        def command(id,role,xy,layer,y,occludes,height,parallax=None):
            return {'id':id,'role':role,'at':xy,'layer':layer,'y_sort':y,'occludes':occludes,'height':height,
                    **({'parallax':parallax} if parallax is not None else {})}
        cmds=[command(k,r,[x,y],0,y,False,0) for k,(r,x,y) in fg.items()]
        for q in d['props_at']:
            if q['role']=='door' and doors.get(tuple(q['cell']),False):
                continue
            cmds.append(command(q['id'],q['role'],position(q['cell'],q['role'],q['raise_px']),
                                q['layer'],center(q['cell'])[1],q['occludes'],2*q['height'],q['parallax']))
        left,feet_y=center(step['at'])
        height=step['height']
        draft,info=compose(canvas,props,{'camera':cam,'actor':{'id':'avatar','image':pawn,
                          'at':[left-pawn.width//2,feet_y-pawn.height-round(height*5)],'layer':3,
                          'y_sort':feet_y,'height':round(height*2)},'commands':cmds})
        audits[str(i)]={'actor_cell':step['at'],'center_world':[left,feet_y],'height':height,
                        'camera':cam,'composition':info}
        if shots:
            results[f'frame-{i:02}.png']=draft
    return {'schema':'mossrail.studio-tiles-preview/v1','terrain':terrain,'seams':seams,'walking':progress,
            'source_props':props_report,'frames':audits,'avatar_rgba_sha256':sha(pawn.tobytes()),
            'avatar_size':list(pawn.size),'atlas_layers':len(fg)},results


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--job',required=True)
    p.add_argument('--zip',action='store_true')
    o=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:
            report,assets=render(w,decode(w.read(o.job,256*1024)[0]),o.zip)
        if not o.zip:
            sys.stdout.buffer.write(encode(report))
        else:
            b=io.BytesIO()
            with zipfile.ZipFile(b,'w') as z:
                z.writestr(zipfile.ZipInfo('review.json'),encode(report))
                for k,im in assets.items():
                    q=io.BytesIO();im.save(q,format='PNG');z.writestr(zipfile.ZipInfo(k),q.getvalue())
            sys.stdout.buffer.write(b.getvalue())
    except (Fault,OSError,ValueError) as e:
        p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())


if __name__=='__main__':main()
