"""Reproduce marked frame animations on native Ronda Neon render/telemetry."""
import argparse
import io
import json
import subprocess
import tempfile
import zipfile
from pathlib import Path

from PIL import Image

from mossrail_art_direction_compare import _decode, _read
from mossrail_document import Fault, Workspace, address, decode, encode, sha
from mossrail_studio_art_bible import integer, keys, require
from mossrail_studio_sprite_sheet import inspect_sheet
from mossrail_studio_sprite_clock import sequence

ROOT = Path(__file__).resolve().parents[1]


def source(w, ref):
    require(keys(ref, ('path','sha256')), 'Expected pinned art.')
    raw = _read(w, ref['path'])
    require(sha(raw)==ref['sha256'], 'Art pin does not match.')
    return _decode(raw, Image)


def lift(im, max_side, pivot, feet, ratio=None):
    if ratio is None:
        ratio = min(1, max_side / im.height)
    w,h = (max(1,round(s*ratio)) for s in im.size)
    coordinate = lambda a: [round(a[0]*ratio), round(a[1]*ratio)]
    return im.resize((w,h), Image.Resampling.NEAREST), coordinate(pivot), {k:coordinate(v) for k,v in feet.items()}


def native(w, project, inputs, count, dst):
    game = decode(w.read(project, 512*1024)[0])
    address(inputs)
    directory = Path(project).parent
    player = game['player']['sprite']
    # Preserve collision/positions and all controls: only remove the existing
    # actor sprite's color samples from the rendering copy, not its frame metadata.
    for r in set(game['sprites'].values()) | set(game['sfx'].values()) | set(game['music']['tracks']) | {
            m['atlas'] for m in game['materials'] if 'atlas' in m}:
        address(r)
        path=dst/r
        path.parent.mkdir(parents=True,exist_ok=True)
        raw=w.read(str(directory/r),2*1024*1024)[0]
        if r==game['sprites'][player]:
            sprite=decode(raw)
            require(all(isinstance(c,list) and all(isinstance(row,str) for row in c) for c in sprite['cels'].values()),
                    'Unsupported native player sprite format.')
            sprite['cels']={k:['.'*len(row) for row in rows] for k,rows in sprite['cels'].items()}
            raw=encode(sprite)
        path.write_bytes(raw)
    (dst/'project.json').write_bytes(encode(game))
    (dst/'input.json').write_bytes(w.read(inputs,512*1024)[0])
    p=subprocess.run([str(w.engine),'--project','project.json','--input','input.json','--frames',str(count),
                      '--scale','1','--capture','1','--screenshots','1','--out','render'],
                     cwd=dst,stdin=subprocess.DEVNULL,capture_output=True,timeout=30)
    require(p.returncode==0, 'Native scene replay failed.', diagnostic=p.stderr.decode(errors='replace')[:300])
    r=dst/'render'
    return decode((r/'telemetry.json').read_bytes()),r


def put(canvas, im, x, y):
    canvas.alpha_composite(im, (x,y))


def run(w, d, include_frames=True):
    require(keys(d,('sheet','props','boxes','markers','segments','clock','project','input','height','captures','equipment')),
            'Unexpected sprite replay manifest.')
    require(integer(d['height'],14,64), 'Logical sprite height must be an integer in 14..64.')
    source_image=source(w,d['sheet'])
    cells, inspection=inspect_sheet(source_image, markers=d['markers'], boxes=d['boxes'], trim=True)
    require(type(d['segments']) is list and 1<=len(d['segments'])<=16, 'Expected bounded replay segments.')
    virtual=[]
    clocks=[]
    for s in d['segments']:
        require(keys(s,('clip','direction','count','support')) and integer(s['count'],1,64)
                and (s['support'] is None or type(s['support']) is dict), 'Invalid segment.')
        result=sequence(d['clock'],s['direction'],s['clip'],0,s['count'])
        clocks.append({'segment':s,'audit':result['audit']})
        virtual.extend((s,k) for k in result['samples'])
    require(1<=len(virtual)<=192,'Timeline over budget.')
    require(type(d['captures']) is list and 1 <= len(d['captures']) <= 20 and
            all(integer(t,0,len(virtual)-1) for t in d['captures']), 'Invalid capture list.')
    cfg=d['equipment']
    require(keys(cfg,('clips','offset')) and type(cfg['clips']) is list and 0<=len(cfg['clips'])<=16
            and all(type(x) is str for x in cfg['clips']) and type(cfg['offset']) is list
            and len(cfg['offset'])==2 and all(integer(v,-64,64) for v in cfg['offset']), 'Invalid equipment layer.')
    props=source(w,d['props']); half=props.width//2
    raw_props=[props.crop((i*half,0,(i+1)*half,props.height)) for i in range(2)]
    require(all(im.getbbox() is not None for im in raw_props),'Blank prop.')
    shadow,equip=[im.crop(im.getchannel('A').point(lambda a:255 if a>=64 else 0).getbbox())
                  for im in raw_props]
    shadow=shadow.resize((d['height']//2, max(3,d['height']//7)),Image.Resampling.NEAREST)
    equip=equip.resize((max(5,d['height']//4),max(6,d['height']//3)),Image.Resampling.NEAREST)
    records,captures=[],{}
    if include_frames:
        for key in ('idle-right','idle-down','idle-up','idle-left','walk-0','run-0','attack-2'):
            captures['source-'+key+'.png']=cells[key]
    with tempfile.TemporaryDirectory(prefix='mossrail-frame-replay-') as tmp:
        state,native_dir=native(w,d['project'],d['input'],len(virtual),Path(tmp))
        ratio=d['height']/max(im.height for im in cells.values())
        past, support_world, max_slip = None,None,0
        peak_correction, peak_anchor_error = 0,0
        for t,((seg,k),telemetry) in enumerate(zip(virtual,state['frames'],strict=True)):
            a=next(x for x in telemetry['entities'] if x['id']=='player')
            world=tuple(a['pivot']); camera=telemetry['camera']
            cel=k['cel']
            require(cel in cells, 'Animation clock points to a missing sprite.')
            meta=inspection['frames'][cel]
            require(meta['pivot']==k['pivot'] and {f:v for f,v in meta['feet'].items() if v is not None}==k['feet'],
                    'Clock anchors differ from the imported cel markers.')
            im,pivot,feet=lift(cells[cel],d['height'],k['pivot'],k['feet'],ratio)
            support = (seg['support'] or {}).get(cel)
            correction=0
            raw_support=None
            if support is not None:
                require(support in feet, 'Support foot needs an authored marker.')
                raw_support=world[0]-pivot[0]+feet[support][0]
                if past != (seg['clip'],support):
                    support_world=raw_support
                correction=max(-4,min(4,support_world-raw_support))
                max_slip=max(max_slip,abs(raw_support+correction-support_world))
                past=(seg['clip'],support)
            else:
                support_world=None;past=None
            x,y=world[0]-camera[0]-pivot[0]+correction,world[1]-camera[1]-pivot[1]
            peak_anchor_error=max(peak_anchor_error,abs(y+pivot[1]+camera[1]-world[1]))
            peak_correction=max(peak_correction,abs(correction))
            records.append({'tick':t,'cel':cel,'segment':seg['clip'],'direction':seg['direction'],
                            'phase':k['phase'],'clock_cues':k.get('cues',[]),'native_pivot':list(world),'camera':camera,
                            'screen_xy':[x,y],'pivot':pivot,'feet':feet,'support':support,'slip_correction_x':correction,
                            'support_residual_x':abs(raw_support+correction-support_world) if raw_support is not None else None})
            if include_frames and t in d['captures']:
                with Image.open(native_dir/f'frame_{t:05d}.png') as raw:
                    canvas=raw.convert('RGBA')
                put(canvas,shadow,world[0]-camera[0]-shadow.width//2,world[1]-camera[1]-shadow.height//2)
                put(canvas,im,x,y)
                if seg['clip'] in cfg['clips']:
                    put(canvas,equip,x+pivot[0]+cfg['offset'][0],y+pivot[1]+cfg['offset'][1])
                captures[f'game-{t:03}.png']=canvas
    report={'schema':'mossrail.studio-sprite-preview/v1','native_replay':True,'resolution':state['resolution'],
            'native_telemetry_sha256':sha(encode(state)),
            'source_inspection':inspection,'clock':clocks,'ticks':records,'max_support_residual_px':max_slip,
            'max_pivot_y_error_px':peak_anchor_error,'max_correction_x_px':peak_correction,
            'scene_preview_kind':'native-render-with-sprite-overlay-not-live-runtime'}
    return report,captures


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--job',required=True)
    p.add_argument('--zip',action='store_true')
    o=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:
            report,images=run(w,decode(w.read(o.job,256*1024)[0]),o.zip)
        if o.zip:
            b=io.BytesIO()
            with zipfile.ZipFile(b,'w') as z:
                z.writestr(zipfile.ZipInfo('review.json'),encode(report))
                for key,img in sorted(images.items()):
                    q=io.BytesIO();img.save(q,format='PNG');z.writestr(zipfile.ZipInfo(key),q.getvalue())
            import sys
            sys.stdout.buffer.write(b.getvalue())
        else:
            print(encode(report).decode(),end='')
    except (Fault,OSError,ValueError) as e:
        p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())


if __name__=='__main__':
    main()
