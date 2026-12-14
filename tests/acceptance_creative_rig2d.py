"""Replay an exported rig, verify weighted deformation and one planted toe."""
import argparse,io,subprocess,sys,tempfile,zipfile
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import decode,encode,sha
def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path);a=p.parse_args()
    q=subprocess.run([sys.executable,'tools/mossrail_creative_rig2d.py','--job',
                     'fixtures/studio-grade/rig2d/harpia-plant.json','--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=20)
    z=zipfile.ZipFile(io.BytesIO(q.stdout));r=decode(z.read('report.json'));poses=decode(z.read('poses.json'))
    assert r['frames']==12 and r['mesh_audit']['separate_sprite_parts']==8 and r['mesh_audit']['max_weights_per_vertex']==2
    assert r['fk_drift_px']>6 and r['ik_drift_px']<1e-7
    assert 1<r['relative_mesh_max_step_px']<5
    assert r['poses'][-1]['sprite']=='fechada' and poses['frames'][0]['pose']['meshes'] and not poses['frames'][-1]['pose'].get('meshes')
    assert sum(len(x['events']) for x in poses['frames'])==1
    for i in r['native_preview']['frames']:
        a1=Image.open(io.BytesIO(z.read(f'preview/east-{i["index"]:02}.png'))).convert('RGBA')
        b1=Image.open(io.BytesIO(z.read(f'preview/west-{i["index"]:02}.png'))).convert('RGBA')
        assert a1.transpose(Image.Transpose.FLIP_LEFT_RIGHT).tobytes()==b1.tobytes()
    with tempfile.TemporaryDirectory(prefix='mossrig2d-reopen-') as td:
        base=Path(td)
        for name in z.namelist():
            if name.startswith('runtime/'):
                dest=base/name;assert dest.resolve().is_relative_to(base)
                dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(z.read(name))
        w=base/'runtime'
        cmd=[str(ROOT/'build/engine'),'animation-2d','sample',str(w/'play.profile.json'),'--rig',str(w/'runtime.rig.json'),
             '--palette',str(w/'palette.scene.json'),'--out',str(base/'verified')]
        opened=subprocess.run(cmd,cwd=ROOT,capture_output=True,check=True,timeout=15)
        assert sha(encode(decode(opened.stdout)))==r['native_sample_sha256']
    if a.evidence:a.evidence.mkdir(parents=True,exist_ok=True);(a.evidence/'harpia-rig.zip').write_bytes(q.stdout)
    sys.stdout.buffer.write(encode({'verified':True,'sample_count':12,'native_package_replayed':True,
         'fk_sliding_px':r['fk_drift_px'],'ik_sliding_px':r['ik_drift_px'],'mesh_max_step':r['relative_mesh_max_step_px'],
         'direction_png_pair_exact':True,'pose_sprite_swap':True}))
if __name__=='__main__':main()
