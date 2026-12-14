"""Bind artistic VFX sprites to actual fictional arena events and audit presentation."""
import argparse
import io
import tempfile
import zipfile
from pathlib import Path
from PIL import Image
from mossrail_document import Workspace,Fault,decode,encode,sha
from mossrail_art_direction_compare import _read,_decode
from mossrail_studio_art_bible import keys,require
from mossrail_arena import run as fight,feedback_track
from mossrail_vfx import run as particles
from mossrail_studio_vfx_layers import compose
from mossrail_studio_vfx_access import review
ROOT=Path(__file__).resolve().parents[1]
KINDS=('impact','magic','smoke','fire','water','warning')
def source(w,p):
    require(keys(p,('path','sha256')),'Expected a pinned image.')
    x=_read(w,p['path'])
    require(sha(x)==p['sha256'],'Pinned image source changed.')
    return _decode(x,Image)
def emitters(event,preset,where,serial,count):
    return {'id':f'{preset}-{serial}','preset':preset,'trigger':{'kind':'event','event':event},
            'shape':{'kind':'point','lo':where,'hi':where},'count':count,'life':6 if preset=='smoke' else 5,
            'velocity':[0,1,0],'spread':2,'accel':[0,0,0],'wind':[0,0,0],'turbulence':0,
            'radius':0,'bounce_ppm':0,'frames':3,'trail':4,'light':90,'density':60,'scale_curve':[[0,900],[1000000,300]]}
def png(im):
    b=io.BytesIO();im.save(b,format='PNG');return b.getvalue()
def run(w,d):
    require(keys(d,('arena','sheet','scene','avatar','guard')),'Unexpected staged fight job.')
    arena=fight(w,d['arena']); track=feedback_track(arena); n=track['frame_count']
    require(1<=n<=100,'Fight exceeded preview bound.')
    raw=decode(w.read(d['arena'],128*1024)[0]); start={x['id']:x['pos'] for x in raw['actors']}
    require(all(not a['knockback'] for a in raw['abilities']),'Staged overlay currently requires a stationary arena.')
    positions={k:[52+p[0]*3,18-p[1],38+p[2]*3] for k,p in start.items()}
    def pt(key):
        a=positions[key];return [a[0],a[2]+34]
    clock={r['tick']:r['display_tick'] for r in arena['timeline']}
    graph={'schema':'mossrail.vfx-graph/v1','ticks':n,'seed':73,'particle_budget':52,'camera':[70,0,50],
           'lod_distance':340,'boxes':[],'emitters':[]}
    actions=[]; warnings=[]; start_cast={}
    for e in arena['events']:
        t=clock[e['tick']]; who=e['source']; target=e.get('target'); token=(who,e.get('ability'))
        if e['type']=='cast' and target:
            start_cast[token]=(t,target)
        if e['type']=='release' and token in start_cast:
            start_t,target=start_cast.pop(token)
            if t>start_t:
                warnings.append({'id':f'warning-{len(warnings)}','start':start_t,'end':t,'foe':target})
        kind={'impact':('impact','smoke','fire') if e.get('critical') else ('impact','smoke'),
              'launched':('magic',),'heal':('water',)}.get(e['type'])
        if kind and target:
            serial=len(actions); key=f'cue-{serial}'
            track['frames'][t]['events'].append({'type':key})
            actions.append({'frame':t,'type':e['type'],'target':target,'id':key,'presets':list(kind),'tier':'critical' if e.get('critical') else ('contact' if e['type']=='impact' else 'support')})
            for name in kind:
                graph['emitters'].append(emitters(key,name,positions[target],serial,4 if name=='impact' else 2))
    require(len(graph['emitters'])<=16 and warnings,'Missing mapped combat or delayed attack events.')
    with tempfile.TemporaryDirectory(prefix='studio-vfx-') as tmp:
        p=Path(tmp);(p/'track.json').write_bytes(encode(track))
        (p/'graph.json').write_bytes(encode(graph))
        (p/'far.json').write_bytes(encode({**graph,'camera':[-1200,0,0]}))
        with Workspace(p,w.engine,read_only=True) as work:
            near=particles(work,'graph.json','track.json',gpu=True)
            far=particles(work,'far.json','track.json',gpu=False)
    sheet=source(w,d['sheet']); sx,sy=sheet.width//3,sheet.height//2
    data={}
    for i,k in enumerate(KINDS):
        yy,xx=divmod(i,3)
        crop=sheet.crop((xx*sx,yy*sy,(xx+1)*sx,(yy+1)*sy))
        b=crop.getchannel('A').point(lambda x:255 if x>=88 else 0).getbbox()
        require(b is not None,'A VFX art cell has no visible effect.')
        im=crop.crop(b)
        im.thumbnail((36,36) if k=='warning' else (13,13),Image.Resampling.NEAREST)
        data[k]=im
    plate=source(w,d['scene']).crop((0,48,280,180))
    for k in start:
        pawn=source(w,d['avatar'] if k in ('willow','pine') else d['guard'])
        x,y=pt(k);plate.alpha_composite(pawn,(x-pawn.width//2,y-pawn.height))
    normal=[];comfort=[]; checks=[]; desc=[]
    for i,frame in enumerate(near['frames']):
        events=[a for a in actions if a['frame']==i]
        logos=[]; highlights=[]; trails=[]; marks=[]; ripples=[]
        for p in frame['particles']:
            asset=p['preset'];im=data[asset]; x,y,z=p['pos']
            alpha=round(max(.24,1-p['age']/p['life'])*760000)
            logos.append({'id':f'p-{p["id"]}','asset':asset,'at':[x-im.width//2,z+34-y//5-im.height//2],
                          'opacity_ppm':alpha})
            if asset=='magic' and len(p['trail'])>=2:
                trails.append({'id':f'trail-{p["id"]}','asset':asset,
                               'points':[[a-im.width//2,c+34-b//5-im.height//2] for a,b,c in p['trail']],
                               'opacity_ppm':450000})
        for e in events:
            x,y=pt(e['target'])
            marks.append({'id':e['id'],'asset':'impact','at':[x-6,y-5],'opacity_ppm':380000 if e['tier']=='critical' else 260000})
            ripples.append({'id':f'ripple-{e["id"]}','center':[x,y],'radius':12,'width':3,'shift':2})
        for a in warnings:
            if a['start']<=i<a['end']:
                x,y=pt(a['foe']);im=data['warning']; at=[x-im.width//2,y-im.height//2]
                highlights.append({'id':a['id'],'asset':'warning','at':at,'opacity_ppm':920000})
                mask=Image.new('L',plate.size)
                mask.paste(im.getchannel('A').point(lambda u:255 if u>=110 else 0),tuple(at))
                checks.append({'id':f'{a["id"]}-{i}','frame':i,'mask':mask,'background':plate,'distance':abs(x-52),'tier':'threat'})
        a,r1=compose(plate,data,{'particles':logos+highlights,'trails':trails,'decals':marks,'ripples':ripples})
        b,r2=compose(plate,data,{'particles':[{**q,'opacity_ppm':q['opacity_ppm']//4} for q in logos]+highlights,
                                  'trails':[],'decals':marks,'ripples':[]})
        normal.append(a);comfort.append(b);desc.append({'frame':i,'normal':r1,'comfort':r2})
    vis=review(normal,fps=60,telegraphs=checks,flash_delta=32,min_flash_area_ppm=10000)
    alt=review(comfort,fps=60,baseline=normal,telegraphs=checks,flash_delta=32,min_flash_area_ppm=10000)
    report={'schema':'mossrail.studio-vfx-combat/v1','arena_state_sha256':sha(encode(arena['timeline'])),
            'actions':actions,'warnings':warnings,'normal':vis,'reduced':alt,'frames':desc,
            'budget':{'near':near['totals'],'far':far['totals'],'limit':graph['particle_budget'],'compute':near['gpu']},
            'intensity_order':['support','contact','critical','threat'],'scope':'real local videogame simulation; effects in a stationary arena preview; software compute parity, no physical GPU timing or photosensitivity certification'}
    artifacts={}
    for i in sorted({0,warnings[0]['start'],*[x['frame'] for x in actions[:4]]}):
        artifacts[f'normal-{i:02}.png']=png(normal[i]);artifacts[f'reduced-{i:02}.png']=png(comfort[i])
    return report,artifacts
def main():
    import argparse,sys
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',required=True);p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:r,files=run(w,decode(w.read(a.job,128*1024)[0]))
        if a.zip:
            b=io.BytesIO()
            with zipfile.ZipFile(b,'w') as z:
                z.writestr(zipfile.ZipInfo('review.json'),encode(r))
                for k,v in sorted(files.items()):z.writestr(zipfile.ZipInfo(k),v)
            sys.stdout.buffer.write(b.getvalue())
        else:sys.stdout.buffer.write(encode(r))
    except (Fault,OSError,ValueError) as e:p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())
if __name__=='__main__':main()
