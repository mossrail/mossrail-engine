"""Exhaust neighborhood masks and verify collision/preview use one projection."""
import argparse,io,subprocess,sys,zipfile
from copy import deepcopy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import Workspace,decode,encode
from mossrail_creative_tile import run,surrounding,neighbors,poly,center,hit,CORNERS
PLAN='fixtures/studio-grade/mosstile/ronda-map.json'
def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path);a=p.parse_args()
    q=subprocess.run([sys.executable,'tools/mossrail_creative_tile.py','--job',PLAN,'--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=14)
    z=zipfile.ZipFile(io.BytesIO(q.stdout));assert z.testzip() is None
    r=decode(z.read('report.json'));cfg=decode((ROOT/PLAN).read_bytes())
    assert len(r['nav_before'])==5 and not r['nav_after']
    assert r['source_seams']=={'native_atlas_pixel_exact':True,'seam_pairs':128,'seam_mismatches':0}
    assert r['repeat_seam_diagnostics']['horizontal_edge_color_changes']>0
    assert r['frames'][0]['occlusion_pixel_deltas']>0 and r['frames'][0]['wang_pairs']==22
    assert r['edits'][0]['cell']==[3,1] and r['edits'][1]['pixel']==[16,16]
    f=[{tuple(t['cell']):t for t in x['tiles']} for x in r['frames']]
    assert f[0][(0,1)]['cel']!=f[1][(0,1)]['cel']
    assert f[0][(3,1)]['collision']==f[0][(3,1)]['polygon']
    cases={}
    with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:
        for mode in ('square','iso','hex'):
            lattice=neighbors(mode)
            around=(*lattice,*CORNERS) if mode!='hex' else lattice
            cases[mode]=2**len(around)
            for m in range(cases[mode]):
                c={(0,0):'g',**{k:'g' if m>>i&1 else 'w' for i,k in enumerate(around)}}
                card,diag,_=surrounding(c,(0,0),mode)
                assert card==m&((1<<len(lattice))-1)
                expected=0 if mode=='hex' else sum((1<<i) for i in range(4) if
                     m>>i&1 and m>>((i+1)%4)&1 and m>>(4+i)&1)
                assert diag==expected
            polys={(x,y):poly((x,y),32,mode) for y in range(3) for x in range(5)}
            assert all(hit(center(k,32,mode),polys)==k for k in polys)
            if mode=='square':continue
            job=deepcopy(cfg);job['mode']=mode
            for e,k in zip(job['edits'],((3,1),(1,1))):e['plane']=list(center(k,32,mode))
            rr,fs=run(w,job)
            assert len(rr['nav_before'])==5 and not rr['nav_after']
            assert rr['frames'][0]['occlusion_pixel_deltas']>0
            assert rr['edits'][0]['cell']==(3,1) and rr['frames'][0]['tiles']
            if a.evidence:
                a.evidence.mkdir(parents=True,exist_ok=True);(a.evidence/(mode+'.png')).write_bytes(fs['map-0.png'])
    if a.evidence:a.evidence.mkdir(parents=True,exist_ok=True);(a.evidence/'tile-proof.zip').write_bytes(q.stdout)
    sys.stdout.buffer.write(encode({'verified':True,'neighbor_cases':cases,'original_seam_pairs':128,
        'collision_projection_matches':True,'single_plane_map_and_atlas_edits':True,
        'navigation_closed_after_edit':True,'animated_atlas_and_depth_occlusion':True}))
if __name__=='__main__':main()
