import argparse,copy,json,sys,tempfile,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_transition import apply,run
from mossrail_art_grid import sha
from mossrail_art_palette_registry import canonical
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
src=ROOT/'fixtures/studio-grade/tiles/ronda-courtyard.json';world=json.loads(src.read_text())
def cell(x,y):
    pos=[x,y];return dict(terrain=world['tiles']['rows'][y][x],navigation=next(q for q in world['solid'] if q['at']==pos),props=[q for q in world['props_at'] if q['cell']==pos])
c=cell(6,2);with_cover=copy.deepcopy(c)
cover=copy.deepcopy(cell(2,2)['props'][0]);cover.update(id='bridge-canopy',cell=[6,2],height=2)
with_cover['props'].append(cover);with_cover['navigation']['occluders']=['bridge-canopy']
m=cell(6,3);bank=copy.deepcopy(m);bank['terrain']='.';bank['navigation'].update(height=2,walkable=True)
p={'revision':sha(canonical(world)),'edits':[{'cell':[6,2],'from':c,'to':with_cover},{'cell':[6,3],'from':m,'to':bank}]}
with tempfile.TemporaryDirectory() as z:
    t=Path(z);f=t/'patch.json';f.write_text(json.dumps(p));o=t/'review.zip'
    r=run(src,f,o);trace=r['walking']['trace']
    assert trace[1]['result']=='traversed' and 'canopy' in trace[1]['occluders']
    assert trace[3]['reason']=='closed_door' and trace[4]['reason']=='opened' and trace[5]['result']=='traversed'
    assert trace[8]['surface']=='bridge' and trace[8]['height']==1 and 'bridge-canopy' in trace[8]['occluders']
    assert trace[9]['reason']=='height_mismatch' and trace[9]['edge_heights']=={'from':1,'to':2}
    assert r['walking']['final']['at']==[8,2] and r['boundary_layout_changed']
    with zipfile.ZipFile(o) as pack:
        out=json.loads(pack.read('map-review.json'));undo=json.loads(pack.read('undo.json'))
        assert pack.read('frame-08.png').startswith(b'\x89PNG')
        assert r['frames']['8']['composition']['draw_order'].index('bridge-canopy')>r['frames']['8']['composition']['draw_order'].index('avatar')
        assert canonical(apply(out,undo)[0])==canonical(world)
    q=copy.deepcopy(p);q['edits'][0]['to']['navigation'].pop('occluders')
    try:apply(world,q);raise AssertionError('art-only edit accepted')
    except ValueError as e:assert 'occlusion metadata' in str(e)
    assert json.loads(src.read_text())==world
a.evidence.write_text(json.dumps({'section':183,'changed':r['changed'],'before_after_boundaries':[r['boundaries_before'],r['boundaries_after']],'walk':[trace[i] for i in [1,3,5,8,9,12]],'rollback_exact':True,'art_only_edit_rejected':True,'scope':'headless Studio terrain/renderer replay with existing authorized ImageGen props'},indent=2)+'\n')
