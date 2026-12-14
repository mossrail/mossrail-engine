"""Run the generated slate/brass from native tool through maps, PBR and exports."""
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_studio_material import validate_maps
from mossrail_document import Fault
JOB='fixtures/studio-grade/material/ronda-night-materials.json'


def test(captures):
    p=subprocess.run([sys.executable,'tools/mossrail_studio_material.py','--job',JOB,'--zip'],cwd=ROOT,
                     check=True,capture_output=True,timeout=45)
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        r=json.loads(z.read('review.json'))
        used=[]
        get=lambda name: Image.open(io.BytesIO(z.read(name)))
        for name,m in r['materials'].items():
            assert m['pre_seam']['seams']['x']['mismatched_pixels']>0
            assert m['post_seam']['opposite_edges_exact']
            assert len(set(m['shading_sha256'].values()))==3
            assert m['bake']['normal_invalid']==0
            assert m['bake']['transfer']['albedo']=='IEC-sRGB'
            assert m['encodes']['android-normal']['metrics']['rgba_exact']
            assert any(a['reason']=='distortion_budget' and a['metrics']['detail_loss_ppm']>=100000
                       for a in m['encodes']['android-albedo']['attempts'])
            assert m['encodes']['android-albedo']['metrics']['rgba_exact']
            for light in ('warm','cold','toon'):
                n=f'{name}/sphere-{light}.png'
                assert get(n).size==(112,112)
                used.append(n)
        assert r['trim_atlas']['extrusion_mismatches']==0
        assert 100<r['decal']['changed_pixels'] and r['decal']['unmasked_changed_pixels']==0
        good={k:get(f'slate/{k}.png') for k in ('albedo','normal','roughness','metallic','ao')}
        bad=dict(good);bad['normal']=good['normal'].copy();bad['normal'].putpixel((3,3),(128,128,128))
        try:
            validate_maps(bad)
            raise AssertionError('Invalid normal accepted')
        except Fault as err:
            assert err.data.get('bad_texels')==1
        good['roughness']=good['roughness'].convert('RGB')
        try:
            validate_maps(good)
            raise AssertionError('Invalid channel count accepted')
        except Fault:
            pass
        if captures:
            captures.mkdir(parents=True,exist_ok=True)
            for n in used+['slate-decal.png','trim-atlas.png']:
                (captures/n.replace('/','-')).write_bytes(z.read(n))
        return {**r,'bad_normal_detected':True,'invalid_roughness_channel_detected':True}


if __name__=='__main__':
    print(json.dumps(test(Path(sys.argv[1]) if len(sys.argv)==2 else None),ensure_ascii=False,indent=2))
