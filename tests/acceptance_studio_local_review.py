"""Check the actual CLI repair against an untouched street plate."""
import argparse,io,json,subprocess,sys,zipfile
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path);a=p.parse_args()
    out=subprocess.run([sys.executable,'tools/mossrail_studio_local_review.py','--job',
                        'fixtures/studio-grade/local-review/ronda-local-review.json','--zip'],
                       cwd=ROOT,check=True,capture_output=True,timeout=15).stdout
    z=zipfile.ZipFile(io.BytesIO(out));assert z.testzip() is None
    r=json.loads(z.read('review.json'))
    ref=Image.open(ROOT/'demos/portable/ronda-neon-gerador/art/game/rua.png').convert('RGBA')
    before=Image.open(io.BytesIO(z.read('before.png')));after=Image.open(io.BytesIO(z.read('after.png')))
    assert after.tobytes()==ref.tobytes() and before.tobytes()!=after.tobytes()
    assert r['changed_pixels']==48 and r['protected_mask_pixels']==9
    assert r['immutable_before_sha256']==r['immutable_after_sha256']
    assert r['silhouette_changed_pixels']==r['alpha_changed_pixels']==0
    assert r['depth_changed']['planes']==[[190,48]] and r['depth_protected']['planes']==[[190,9]]
    assert r['color']['rgb_abs_channel_total']>0 and r['history'][0]['parent'] is None
    h=r['history'][0];assert h['before_rgba']!=h['after_rgba'] and h['reviewer'] and h['comment']
    pair=Image.open(io.BytesIO(z.read('comparison.png')));w,h=pair.size
    assert (w,h)==(288,132) and pair.getpixel((48,42))==before.getpixel((89,61))
    ov=Image.open(io.BytesIO(z.read('overlay.png')))
    assert ov.getpixel((48,42))==(255,22,130,255) and ov.getpixel((114,102))==(29,236,223,255)
    if a.evidence:
        a.evidence.mkdir(parents=True,exist_ok=True)
        for name in z.namelist():(a.evidence/name).write_bytes(z.read(name))
    print(json.dumps({'verified':True,'changed':48,'immutable':r['immutable_pixels'],
                      'explicitly_protected':9,'matches_original_rgba':True,'silhouette_changed':0,
                      'depth_planes':r['depth_changed']['planes'],'review_revision':r['history'][0]['revision']}))
if __name__=='__main__':main()
