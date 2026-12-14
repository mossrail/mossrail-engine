"""Ecologically authored regions, streamed traversal and a persistent site clue."""
import argparse,io,zipfile,re
from pathlib import Path
from mossrail_document import Workspace,Fault,decode,encode
from mossrail_studio_art_bible import require,keys,integer
from mossrail_studio_world_ecology import generate
from mossrail_studio_world_tour import tour,decode_state
from mossrail_open_world import run as terrain_engine
from mossrail_studio_vfx_combat import source,png
from mossrail_studio_tiles_composite import import_sheet
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
def run(w,d):
    require(keys(d,('chunks','cells','rules','seed','history','hidden_clue','landmarks','length','terrain_plan',
                    'atlas','backdrop','avatar')) and integer(d['length'],64,512),'Invalid story world.')
    last=d['length']-1
    require(d['chunks'][0]['start']==0 and d['chunks'][-1]['end']==last+1,'The authored world must cover the route.')
    require(set(d['history'])==set(c['id'] for c in d['chunks'])==set(c['id'] for c in d['cells']),
            'Every chunk needs one ecological cell and one world-history entry.')
    for name,r in d['history'].items():
        require(keys(r,('history','module','condition','clue')) and all(type(v) is str and 1<=len(v)<=300 for v in r.values()),
                'Authored locations require a historical clue and physical module.')
    trail=list(range(last+1))+list(range(last-1,-1,-1))
    edit=d['hidden_clue']
    require(keys(edit,('tick','chunk','key','value')),'Expected one persistent world clue.')
    story=generate(d['cells'],d['rules'],seed=d['seed'],ticks=[0,12,24,48,72,96,120])
    full=tour(d['chunks'],trail,capacity=3,lookahead=1,edits=[edit])
    durable=full['snapshot']
    state=decode_state(d['chunks'],durable)
    require(state[edit['chunk']][edit['key']]==edit['value'],'Persisted clue was not restored.')
    by={q['id']:q['biome'] for q in d['cells']}
    biomes=[{'x':b['x'],'tick':b['tick'],'from':by[a['chunk']],'to':by[b['chunk']]}
            for a,b in zip(full['frames'],full['frames'][1:]) if by[a['chunk']]!=by[b['chunk']]]
    # A new session starts after eviction, using only the compact saved state.
    resume=tour(d['chunks'],[0,edit['tick']],capacity=2,lookahead=1,snapshot=durable)
    raw=terrain_engine(w,d['terrain_plan'])
    sample_frames=[]
    for t in raw['frames']:
        sample_frames.append({'frame':t['frame'],'camera':t['camera'],'loaded':t['loaded'],'unloaded':t['unloaded'],
                              'weather':t['environment']['weather'],'center':t['center'],'missing':t['missing']})
    roundtrip={**raw['stats'],'frames':sample_frames,'checkpoint':raw['checkpoint']}
    art=source(w,d['atlas']); rw,rh=art.size; art=art.crop((0,0,rw-rw%4,rh-rh%2))
    props,_=import_sheet(art,None)
    scene=source(w,d['backdrop']).crop((0,48,240,176));player=source(w,d['avatar'])
    shots={}
    placed={a["cell"]:a["prop"] for a in story["placements"]}
    for name,marker in d['landmarks'].items():
        require(bool(re.fullmatch(r'[a-z][a-z0-9-]{0,48}',name)) and keys(marker,('assets','weather_rgb')) and type(marker['assets']) is list and
                all(a in props for a in marker['assets']) and type(marker['weather_rgb']) is list and
                len(marker['weather_rgb'])==3 and all(integer(a,0,255) for a in marker['weather_rgb']),
                'Unknown art module or weather tint.')
        im=Image.blend(scene,Image.new('RGBA',scene.size,(*marker['weather_rgb'],255)),.12)
        witness=placed.get(name)
        require(witness in props,'Landmark has no supported contextual prop.')
        for i,role in enumerate([*marker['assets'][:2],witness]):
            obj=props[role]; x=obj.getchannel('A').point(lambda u:255 if u>=64 else 0).getbbox()
            require(x is not None,'Empty landmark art.')
            obj=obj.crop(x);obj.thumbnail((72,58),Image.Resampling.NEAREST)
            im.alpha_composite(obj,(16+i*70,70-obj.height))
        im.alpha_composite(player,(125,49))
        shots[name+'.png']=png(im)
    return {'schema':'mossrail.studio-world-story/v1','history':d['history'],'ecology':story,'tour':full,
            'fresh_session_retry':resume,'existing_open_world':roundtrip,'traversal_steps':len(trail),'biome_transitions':biomes,
            'art_scale':{'source_avatar_size':list(player.size),'tile_px':32},
            'scope':'authored side-trail along one axis, separate 3D terrain streaming probe, mockup composition not a published open world'},shots
def main():
    import sys
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',required=True);p.add_argument('--zip',action='store_true');o=p.parse_args()
    try:
        with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:r,files=run(w,decode(w.read(o.job,256*1024)[0]))
        if o.zip:
            b=io.BytesIO()
            with zipfile.ZipFile(b,'w') as z:
                z.writestr(zipfile.ZipInfo('review.json'),encode(r))
                for k,v in files.items():z.writestr(zipfile.ZipInfo(k),v)
            sys.stdout.buffer.write(b.getvalue())
        else:sys.stdout.buffer.write(encode(r))
    except (Fault,OSError,ValueError) as e:p.exit(2,encode(e.data if isinstance(e,Fault) else {'message':str(e)}).decode())
if __name__=='__main__':main()
