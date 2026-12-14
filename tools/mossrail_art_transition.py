"""Art 183: patch terrain art, navigation and occlusion as one reviewed unit."""
import argparse,copy,io,json
from pathlib import Path
from mossrail_art_grid import need,rawzip,sha
from mossrail_art_palette_registry import canonical,name
from mossrail_document import Workspace,Fault
from mossrail_studio_tiles import render,ROOT

def apply(world,patch):
    need(sha(canonical(world))==patch['revision'],'stale map revision')
    changes=patch['edits'];need(1<=len(changes)<=64,'patch size')
    out=copy.deepcopy(world);tiles=out['tiles'];rows=tiles['rows'];solid={tuple(c['at']):c for c in out['solid']}
    seen=set();inverse=[];audit=[]
    for e in changes:
        pos=e['cell'];need(len(pos)==2 and all(type(i) is int for i in pos),'invalid position')
        x,y=pos;key=(x,y);need(0<=y<len(rows) and 0<=x<len(rows[y]) and key in solid and key not in seen,'unknown or repeated cell');seen.add(key)
        sym=rows[y][x];props=[q for q in out['props_at'] if q['cell']==pos]
        old={'terrain':sym,'navigation':copy.deepcopy(solid[key]),'props':props}
        before=e['from'];after=e['to'];need(before==old,'cell precondition failed')
        need(set(after)==set(old) and after!=old and after['terrain'] in tiles['materials'],'invalid transition edit')
        nav=after['navigation'];need(nav['at']==pos,'navigation must use the same cell')
        ids=[]
        for q in after['props']:
            need(q['cell']==pos,'prop must use the same cell')
            if q['occludes']:ids.append(name(q['id']))
        need(sorted(ids)==sorted(nav.get('occluders',[])),'occlusion metadata and draw props disagree')
        need(after['terrain']!='~' or not nav['walkable'],'water cannot be a walkable floor; use bridge height')
        need(('bridge_height' in nav)==any(q['role']=='bridge' for q in after['props']),'bridge deck must pair art and navigation')
        need(('door_open' in nav)==any(q['role']=='door' for q in after['props']),'door must pair art and navigation')
        need(('ramp' in nav)==any(q['role']=='ramp' for q in after['props']),'ramp must pair art and navigation')
        rows[y]=rows[y][:x]+after['terrain']+rows[y][x+1:];solid[key]=copy.deepcopy(nav)
        # Preserve original position of existing IDs and append only newly placed ones.
        # Record the global original prop order so undo is byte-identical.
        current={q['id']:copy.deepcopy(q) for q in after['props']};need(len(current)==len(after['props']),'duplicate prop in cell')
        placed=[]
        for q in out['props_at']:
            if q['cell']!=pos:placed.append(q)
            elif q['id'] in current:placed.append(current.pop(q['id']))
        placed.extend(current.values());out['props_at']=placed
        inverse.append(dict(cell=pos,from_=after,to=old));audit.append(dict(cell=pos,before=sym,after=after['terrain']))
    out['solid']=list(solid.values())
    if 'prop_order' in patch:
        order=patch['prop_order'];by={q['id']:q for q in out['props_at']}
        need(len(order)==len(by)==len(out['props_at']) and set(order)==set(by),'invalid pinned prop order')
        out['props_at']=[by[k] for k in order]
    need(len({q['id'] for q in out['props_at']})==len(out['props_at']),'duplicate global prop id')
    undo={'revision':sha(canonical(out)),'edits':[{'cell':q['cell'],'from':q['from_'],'to':q['to']} for q in reversed(inverse)],
          'prop_order':[q['id'] for q in world['props_at']]}
    return out,undo,audit

def run(source,patchfile,out):
    world=json.loads(source.read_text());p=json.loads(patchfile.read_text());next_,undo,audit=apply(world,p)
    restored,_,_=apply(next_,undo);need(canonical(restored)==canonical(world),'rollback did not restore the source')
    with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:
        original,_=render(w,world,False);review,frames=render(w,next_)
    r=dict(operation='art.183',source_revision=p['revision'],next_revision=undo['revision'],changed=audit,boundaries_before=original['terrain']['transition_boundaries'],boundaries_after=review['terrain']['transition_boundaries'],boundary_layout_changed=[c['edge_mask'] for c in original['terrain']['cells']]!=[c['edge_mask'] for c in review['terrain']['cells']],walking=review['walking'],frames=review['frames'])
    files={'report.json':canonical(r),'map-review.json':canonical(next_),'undo.json':canonical(undo)}
    for k,v in frames.items():
        b=io.BytesIO();v.save(b,format='PNG');files[k]=b.getvalue()
    rawzip(out,files);return r
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('patch',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:r=run(a.source,a.patch,a.out);print(json.dumps({'edits':len(r['changed']),'moves':r['walking']['traversed']}))
    except (Fault,ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Transition: '+str(e)+'\n')
