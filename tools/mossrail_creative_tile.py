"""MossTile: one projected editing plane for Wang tiles, navigation and occlusion."""
import argparse,io,sys,zipfile
from collections import deque
from pathlib import Path
from PIL import Image,ImageDraw
from mossrail_document import Workspace,Fault,decode,encode,sha
from mossrail_studio_tiles import source,stitch
from mossrail_creative_pixel import pixel

ROOT=Path(__file__).resolve().parents[1]
ORTH=((0,-1),(1,0),(0,1),(-1,0))
HEX=((1,0),(0,1),(-1,1),(-1,0),(0,-1),(1,-1))
CORNERS=((1,-1),(1,1),(-1,1),(-1,-1))
def need(v,m):
    if not v:raise ValueError(m)
def shape(x,k):return type(x) is dict and x.keys()==set(k)
def integer(x,a,b):return type(x) is int and a<=x<=b
def pair(x,a,b):return type(x) is list and len(x)==2 and all(integer(y,a,b) for y in x)
def neighbors(mode):return HEX if mode=='hex' else ORTH
def center(k,t,mode):
    x,y=k
    if mode=='square':return x*t+t//2,y*t+t//2
    if mode=='iso':return (x-y)*t//2,(x+y)*t//4
    return x*t*3//4,t*y+x*t//2
def poly(k,t,mode):
    x,y=center(k,t,mode);a=t//2;b=t//4
    p=((-a,-a),(a,-a),(a,a),(-a,a)) if mode=='square' else (
       ((0,-b),(a,0),(0,b),(-a,0)) if mode=='iso' else ((-b,-a),(b,-a),(a,0),(b,a),(-b,a),(-a,0)))
    return [(x+u,y+v) for u,v in p]
def hit(coords,polys):
    x,y=coords
    for k,p in polys.items():
        crosses=[(b[0]-a[0])*(y-a[1])-(b[1]-a[1])*(x-a[0]) for a,b in zip(p,p[1:]+p[:1])]
        if all(v>=0 for v in crosses) or all(v<=0 for v in crosses):return k
    return None
def surrounding(rows,k,mode):
    s=rows.get(k);x,y=k;cfg=neighbors(mode)
    cells=[rows.get((x+dx,y+dy)) for dx,dy in cfg]
    edges=['void:'+s if v is None else '|'.join(sorted((v,s))) for v in cells]
    mask=sum(1<<i for i,v in enumerate(cells) if v==s)
    verts=0
    if mode!='hex':
        for i,(dx,dy) in enumerate(CORNERS):
            if cells[i]==s and cells[(i+1)%4]==s and rows.get((x+dx,y+dy))==s:verts|=1<<i
    return mask,verts,edges
def path(rows,p,start,goal,mode):
    ok=lambda k:k in rows and p[rows[k]]['walkable']
    if not ok(start) or not ok(goal):return []
    q=deque([start]); prev={start:None}
    while q:
        k=q.popleft()
        if k==goal:
            out=[]
            while k is not None:out.append(k);k=prev[k]
            return out[::-1]
        for x,y in neighbors(mode):
            n=(k[0]+x,k[1]+y)
            if n not in prev and ok(n):prev[n]=k;q.append(n)
    return []
def artwork(tile,poly):
    x=min(k[0] for k in poly);y=min(k[1] for k in poly)
    w=max(k[0] for k in poly)-x;h=max(k[1] for k in poly)-y
    im=tile.resize((w,h),Image.Resampling.NEAREST) if tile.size!=(w,h) else tile.copy()
    mask=Image.new('L',(w,h));ImageDraw.Draw(mask).polygon([(u-x,v-y) for u,v in poly],fill=255)
    if min(mask.getextrema())==0:
        from PIL import ImageChops
        im.putalpha(ImageChops.multiply(mask,im.getchannel('A')))
    return im,(x,y)
def frame(seq,ms):
    stop=sum(f['duration_ms'] for f in seq);t=ms%stop
    for e in seq:
        if t<e['duration_ms']:return e['cel']
        t-=e['duration_ms']
    raise ValueError('Invalid tile timeline.')
def run(ws,d):
    need(shape(d,('mode','tile','atlas','cels','materials','rows','edits','ticks_ms','start','goal','actor','seam_validation'))
         and d['mode'] in ('square','iso','hex') and integer(d['tile'],8,64) and d['tile']%4==0,'Invalid tile projection.')
    t=d['tile'];mode=d['mode'];atlas=source(ws,d['atlas'])
    cels={}
    for k,p in d['cels'].items():
        need(type(k) is str and len(k)<=48 and pair(p,0,4096) and p[0]+t<=atlas.width and p[1]+t<=atlas.height,'Invalid native atlas rectangle.')
        x,y=p;cels[k]=atlas.crop((x,y,x+t,y+t))
    need(1<=len(cels)<=64,'Atlas cell limit.')
    p=d['materials'];need(type(p) is dict and 2<=len(p)<=12,'Invalid terrain library.')
    bit_limit=(1<<len(neighbors(mode)))-1
    for s,a in p.items():
        need(type(s) is str and len(s)==1 and shape(a,('default','bitmask','walkable','height'))
             and type(a['walkable']) is bool and integer(a['height'],0,9) and type(a['bitmask']) is dict and
             all(k.isdecimal() and integer(int(k),0,bit_limit) for k in a['bitmask']),'Invalid terrain rules.')
        for v in (a['default'],*a['bitmask'].values()):
            need(type(v) is list and 1<=len(v)<=8 and all(shape(f,('cel','duration_ms')) and f['cel'] in cels
                 and integer(f['duration_ms'],10,2000) for f in v),'Invalid animated tile choice.')
    rr=d['rows'];need(type(rr) is list and 1<=len(rr)<=32 and type(rr[0]) is str and 1<=len(rr[0])<=32
                     and all(type(r) is str and len(r)==len(rr[0]) and set(r)<=p.keys() for r in rr),'Bad shared map.')
    ww,hh=len(rr[0]),len(rr)
    rows={(x,y):s for y,row in enumerate(rr) for x,s in enumerate(row)}
    polys={k:poly(k,t,mode) for k in rows}
    original=rows.copy()
    need(pair(d['start'],0,31) and pair(d['goal'],0,31) and tuple(d['start']) in rows and tuple(d['goal']) in rows,
         'Navigation endpoints outside map.')
    start,goal=tuple(d['start']),tuple(d['goal'])
    before=path(original,p,start,goal,mode); edits=[]
    need(type(d['edits']) is list and len(d['edits'])<=32,'Too many map edits.')
    for e in d['edits']:
        need(type(e) is dict and pair(e.get('plane'),-4096,4096),'Expected shared plane coordinate.')
        k=hit(e['plane'],polys);need(k is not None,'Paint coordinate missed the map.')
        if e.get('op')=='paint':
            need(shape(e,('op','plane','terrain')) and e['terrain'] in p,'Unknown map terrain.')
            a=rows[k];rows[k]=e['terrain'];edits.append({'kind':'map','cell':k,'before':a,'after':rows[k]})
        elif e.get('op')=='tile-pixel':
            need(shape(e,('op','plane','color','ms')) and integer(e['ms'],0,10000),'Invalid tile edit.')
            bit,_,_=surrounding(rows,k,mode);r=p[rows[k]]
            name=frame(r['bitmask'].get(str(bit),r['default']),e['ms']);bounds=polys[k]
            l,top=min(x for x,_ in bounds),min(y for _,y in bounds)
            wid=max(x for x,_ in bounds)-l;hei=max(y for _,y in bounds)-top
            q=(min(t-1,(e['plane'][0]-l)*t//wid),min(t-1,(e['plane'][1]-top)*t//hei))
            cels[name].putpixel(q,tuple(pixel(e['color'])));edits.append({'kind':'atlas','cell':k,'cel':name,'pixel':q})
        else:raise ValueError('Unknown map editor operation.')
    bounds=[v for p_ in polys.values() for v in p_]
    ox=2*t-min(x for x,_ in bounds);oy=2*t-min(y for _,y in bounds)
    wid=ox+max(x for x,_ in bounds)+2*t;hei=oy+max(y for _,y in bounds)+2*t
    need(wid*hei<=1048576,'Tile preview area too large.')
    a=d['actor'];need(shape(a,('pin','cell','z','height_px')) and pair(a['cell'],0,31) and tuple(a['cell']) in rows
                       and integer(a['z'],0,9) and integer(a['height_px'],8,64),'Invalid actor anchor.')
    actor=source(ws,a['pin']);need(actor.height==a['height_px'] and actor.width<=t*2,'Actor scale must be native.')
    timestamps=d['ticks_ms'];need(type(timestamps) is list and 2<=len(timestamps)<=8 and all(integer(ms,0,10000) for ms in timestamps),'Invalid preview timeline.')
    frames=[];fs={}
    for i,ms in enumerate(timestamps):
        canvas=Image.new('RGBA',(wid,hei)); info={}
        depth=[]
        for k,s in sorted(rows.items(),key=lambda v:(center(v[0],t,mode)[1],center(v[0],t,mode)[0])):
            bit,verts,edges=surrounding(rows,k,mode);rule=p[s];name=frame(rule['bitmask'].get(str(bit),rule['default']),ms)
            img,(x,y)=artwork(cels[name],polys[k]);xy=(ox+x,oy+y)
            if rule['height']>a['z']:depth.append((k,img,xy))
            else:canvas.alpha_composite(img,xy)
            hull=polys[k]
            info[k]={'cell':k,'center':center(k,t,mode),'polygon':hull,'collision':hull if not rule['walkable'] else None,
                     'height':rule['height'],'bitmask':bit,'corner_mask':verts,'wang_edges':edges,'cel':name}
        ax,ay=center(tuple(a['cell']),t,mode)
        at=(ax+ox-actor.width//2,ay+oy-actor.height//2)
        under=canvas.copy()
        for _,img,xy in depth:under.alpha_composite(img,xy)
        under.alpha_composite(actor,at)
        exposed=under.tobytes()
        canvas.alpha_composite(actor,at)
        for _,img,xy in depth:canvas.alpha_composite(img,xy)
        pairs=0
        for k,desc in info.items():
            for j,(x,y) in enumerate(neighbors(mode)):
                other=(k[0]+x,k[1]+y)
                if other in info:
                    need(desc['wang_edges'][j]==info[other]['wang_edges'][(j+len(neighbors(mode))//2)%len(neighbors(mode))],
                         'Opposite Wang edges do not match.')
                    pairs+=1
        frames.append({'ms':ms,'wang_pairs':pairs//2,'tiles':list(info.values()),
                       'occlusion_pixel_deltas':sum(a!=b for a,b in zip(exposed,canvas.tobytes()))})
        b=io.BytesIO();canvas.save(b,format='PNG');fs[f'map-{i}.png']=b.getvalue()
    seam=d['seam_validation'];need(shape(seam,('from','size')) and pair(seam['from'],0,4096)
                                  and pair(seam['size'],2,8),'Invalid original seam grid.')
    sx,sy=seam['size'];preview,detail=stitch(atlas,['x'*sx]*sy,t,seam['from'])
    out=Image.new('RGBA',(preview.width*2,preview.height*2))
    for x in range(2):
        for y in range(2):out.paste(preview,(x*preview.width,y*preview.height))
    ry=out.crop((preview.width-1,0,preview.width,preview.height))
    wrap={'horizontal_edge_color_changes':sum(ry.getpixel((0,y))!=preview.getpixel((0,y)) for y in range(preview.height)),
          'vertical_edge_color_changes':sum(preview.getpixel((x,preview.height-1))!=preview.getpixel((x,0)) for x in range(preview.width))}
    b=io.BytesIO();out.save(b,format='PNG');fs['repeat-preview.png']=b.getvalue()
    return {'schema':'mossrail.mosstile/v1','mode':mode,'tile':t,'view_offset':[ox,oy],'edits':edits,
            'nav_before':before,'nav_after':path(rows,p,start,goal,mode),'frames':frames,
            'source_seams':detail,'repeat_seam_diagnostics':wrap,'projection_is_shared':True},fs
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',required=True);p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:r,fs=run(w,decode(w.read(a.job,192*1024)[0]))
        if not a.zip:sys.stdout.buffer.write(encode(r));return 0
        f=io.BytesIO()
        with zipfile.ZipFile(f,'w',zipfile.ZIP_DEFLATED) as z:
            for n,v in sorted({**fs,'report.json':encode(r)}.items()):z.writestr(n,v)
        sys.stdout.buffer.write(f.getvalue());return 0
    except (Fault,OSError,ValueError,KeyError,TypeError) as e:p.exit(2,encode(e.data if isinstance(e,Fault) else {'error':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
