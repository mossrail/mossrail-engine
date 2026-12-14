"""Single loop: terrain, visual covers, blocked gate, ramp and bridge."""
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
JOB='fixtures/studio-grade/tiles/ronda-courtyard.json'


def test(captures):
    p=subprocess.run([sys.executable,'tools/mossrail_studio_tiles.py','--job',JOB,'--zip'],cwd=ROOT,
                     check=True,capture_output=True,timeout=30)
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        r=json.loads(z.read('review.json'))
        walk=r['walking']['trace'];frame=r['frames'];ground=r['terrain']
        assert ground['size']==[9,5] and ground['tile_px']==32
        assert ground['transition_boundaries']>0 and any(x['corner_mask']>0 for x in ground['cells'])
        assert r['seams']=={'native_atlas_pixel_exact':True,'seam_pairs':2432,'seam_mismatches':0}
        for i,name in enumerate(('rail','canopy','roof')):
            assert walk[i]['result']=='traversed'
            a=frame[str(i)]['composition']
            assert not a['collision_changed']
            assert a['draw_order'].index('avatar')<a['draw_order'].index(name)
            assert next(q for q in a['actor_overlap'] if q['id']==name)['cover_pixels']>20
        assert walk[3]['reason']=='closed_door' and walk[3]['at']==walk[2]['at']
        assert walk[4]['reason']=='opened' and walk[5]['at']==[4,2] and walk[5]['result']=='traversed'
        assert walk[6]['height']==0.5 and walk[7]['reason']=='ramp_side'
        assert walk[8]['height']==1 and walk[8]['surface']=='bridge' and walk[9]['reason']=='not_walkable'
        assert walk[11]['reason']=='height_mismatch' and walk[12]['at']==[8,2]
        sky=lambda n: next(q for q in frame[n]['composition']['projected'] if q['id']=='skyline')['screen_xy']
        assert sky('12')[0]==sky('10')[0]-6 and frame['12']['camera']==[18,0]
        assert r['avatar_size']==[14,30]
        assert all(f['center_world']==[15+f['actor_cell'][0]*32+16,36+f['actor_cell'][1]*32+16] for f in frame.values())
        shot_names=('frame-01.png','frame-02.png','frame-03.png','frame-08.png','frame-12.png')
        if captures:
            captures.mkdir(parents=True,exist_ok=True)
        for name in shot_names:
            b=z.read(name)
            assert Image.open(io.BytesIO(b)).size==(303,196)
            if captures:
                (captures/name).write_bytes(b)
        return {**r,'captures_verified':shot_names,'scope':'Headless logical-grid preview using Ronda Neon ImageGen assets; does not replace native Ronda Neon scene/player.'}


if __name__=='__main__':
    print(json.dumps(test(Path(sys.argv[1]) if len(sys.argv)==2 else None),ensure_ascii=False,indent=2))
