"""Validate both packers, forced rotation, alpha slicing and byte-perfect reconstruction."""
import argparse,io,subprocess,sys,zipfile
from pathlib import Path
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import Workspace,decode,encode,sha
from mossrail_creative_atlas import run,recover
from mossrail_studio_pixel_layers import verify_extrusion
D=ROOT/'fixtures/studio-grade/mossatlas'
def generate():
    tech=D/'technical-islands.png';im=Image.new('RGBA',(14,9));w=ImageDraw.Draw(im)
    w.rectangle((1,2,5,6),fill=(45,120,189,255));w.rectangle((8,1,12,6),fill=(189,65,30,255))
    im.putpixel((3,3),(5,173,70,0));im.save(tech)
    def pin(p):return {'path':str(p.relative_to(ROOT)),'sha256':sha(p.read_bytes())}
    art=ROOT/'demos/portable/ronda-neon-gerador/art/game'
    items=[dict(id='auto',pin=pin(tech),slicing={'mode':'connected','min_pixels':5})]
    for n,w in [('viajante',14),('guardiao',15)]:
        items.append(dict(id=n,pin=pin(art/(n+'.png')),slicing={'mode':'manual',
                          'regions':[{'name':'sprite','rect':[0,0,w,30],'pivot':[w//2,29]}]}))
    (D/'ronda-atlas.json').write_bytes(encode(dict(packer='maxrects',size=[128,24],padding=2,extrusion=2,rotate=True,trim=True,inputs=items)))
def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path);p.add_argument('--write-fixture',action='store_true');a=p.parse_args()
    if a.write_fixture:generate()
    job=decode((D/'ronda-atlas.json').read_bytes());proof={}
    with Workspace(ROOT,ROOT/'build/engine',read_only=True) as w:
        for mode in ('maxrects','skyline'):
            j={**job,'packer':mode};r,b=run(w,j);other,raw=run(w,j)
            assert r==other and b==raw and r['reconstructed_all_rgba'] and r['base_level_extrusion_verified']
            assert len(r['regions'])==4 and r['rotated_regions']>=2
            atlas=Image.open(io.BytesIO(b)).convert('RGBA')
            for d in r['regions']:
                assert sha(recover(atlas,d).tobytes())==d['source_rgba_sha256']
                assert verify_extrusion(atlas,d['packed_rect'],2)
                if d['slicing']=='connected' and d['source_rect'][0]==1:
                    assert recover(atlas,d).getpixel((2,1))==(5,173,70,0)
            proof[mode]={'atlas_sha256':r['atlas_sha256'],'cells':4,'rotated':r['rotated_regions']}
            if a.evidence:
                a.evidence.mkdir(parents=True,exist_ok=True)
                (a.evidence/(mode+'.png')).write_bytes(b);(a.evidence/(mode+'.json')).write_bytes(encode(r))
    q=subprocess.run([sys.executable,'tools/mossrail_creative_atlas.py','--job',
                     'fixtures/studio-grade/mossatlas/ronda-atlas.json','--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=10)
    z=zipfile.ZipFile(io.BytesIO(q.stdout));assert z.testzip() is None
    assert decode(z.read('regions.json'))['atlas_sha256']==proof['maxrects']['atlas_sha256']
    sys.stdout.buffer.write(encode({'verified':True,'algorithms':proof,'automatic_slices':2,'manual_slices':2,
                                   'deterministic_rebuild':True,'recovered_hidden_rgb':True,'edge_extrusion_exact':True}))
if __name__=='__main__':main()
