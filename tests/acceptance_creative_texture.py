"""Verify generated surface import, seam strokes, three mips and lit mesh renders."""
import argparse,io,subprocess,sys,zipfile
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import decode,encode,sha
JOB='fixtures/studio-grade/mosstexture/ronda-material-paint.json'
def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path);a=p.parse_args()
    q=subprocess.run([sys.executable,'tools/mossrail_creative_texture.py','--job',JOB,'--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=15)
    z=zipfile.ZipFile(io.BytesIO(q.stdout));assert z.testzip() is None;r=decode(z.read('report.json'))
    assert r['generated_source_sha256']==decode((ROOT/JOB).read_bytes())['surface']['pin']['sha256']
    assert not r['uv_overlaps'] and r['padding_texels']>0
    assert r['seams']==[{'faces':[0,3],'sample_pairs':8,'world_equal_max':0.0,'atlas_albedo_delta_max':0.0}]
    assert 0<r['painted_texels_by_layer']['corner-stencil']<r['painted_texels_by_layer']['seam-pass']
    for k in ('albedo','normal-world','ao','height','roughness','metallic'):
        for j in range(3):
            with Image.open(io.BytesIO(z.read(f'{k}-{j}.png'))) as im:assert im.size==(96>>j,96>>j)
    assert set(r['lights'])=={'warm','cold'} and r['lights']['warm']!=r['lights']['cold']
    for k,v in r['lights'].items():
        b=z.read(k+'-preview.png');assert sha(b)==v and Image.open(io.BytesIO(b)).size==(150,104)
    if a.evidence:a.evidence.mkdir(parents=True,exist_ok=True);(a.evidence/'material-proof.zip').write_bytes(q.stdout)
    sys.stdout.buffer.write(encode({'verified':True,'pbr_texture_channels':6,'mip_levels':3,'light_profiles':2,
          'paired_seam_samples':8,'seam_albedo_max_delta':0.0,'generated_texture_preserved':True,'curvature_stencil_applied':True}))
if __name__=='__main__':main()
