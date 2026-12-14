"""Check Bézier flattening, winding/topology, tessellation and safe SVG roundtrip."""
import argparse,io,subprocess,sys,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import decode,encode,sha
from mossrail_creative_vector import svg_import,run,flatten,edit_controls
PLAN=ROOT/'fixtures/studio-grade/mossvector/technical-plan.json'
def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path);a=p.parse_args()
    q=subprocess.run([sys.executable,'tools/mossrail_creative_vector.py','--input',str(PLAN),'--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=15)
    z=zipfile.ZipFile(io.BytesIO(q.stdout));assert z.testzip() is None
    r=decode(z.read('receipt.json'));a1=r['paths'];s=z.read('vector.svg')
    assert r['svg_sha256']==sha(s) and r['aa_pixels']>10 and r['text_glyphs']['curve']==7
    assert a1['winding']['fill_area']==40*38-17*16
    assert a1['winding']['loops_winding'][0]>0>a1['winding']['loops_winding'][1]
    assert a1['cross']['fill_area']==8*22 and a1['offset']['fill_area']>a1['overlap']['fill_area']
    assert a1['bow']['fill_area']==200 and a1['bow']['triangles']==2
    assert all(abs(v['triangle_area']-v['fill_area'])<1e-5 for v in a1.values())
    f,_=flatten('M 14 72 C 38 48 77 48 105 72');coords=f[0][0]
    assert len(coords)>8 and coords[0]==(14.,72.) and coords[-1]==(105.,72.)
    d=decode(PLAN.read_bytes());edited=edit_controls(d,[{'path':'curve','subpath':0,'segment':0,'control':1,'at':[38,66]}])
    assert edited['draws'][-1]['d']!=d['draws'][-1]['d'] and run(edited)[0]['preview_sha256']!=r['preview_sha256']
    re,_,pix=run(svg_import(s))
    assert re['text_glyphs']==r['text_glyphs'] and re['paths']['winding']['fill_area']==a1['winding']['fill_area']
    assert re['preview_sha256']==r['preview_sha256']
    try:svg_import(s.replace(b'</svg>',b'<image href="external.png"/></svg>'))
    except ValueError:pass
    else:raise AssertionError('External SVG node was not rejected')
    if a.evidence:a.evidence.mkdir(parents=True,exist_ok=True);(a.evidence/'vector-proof.zip').write_bytes(q.stdout)
    sys.stdout.buffer.write(encode({'verified':True,'bezier_segments':len(coords)-1,'self_intersection_faces':2,
         'winding_hole_exact':True,'intersection_area':a1['cross']['fill_area'],'antialiased_pixels':r['aa_pixels'],
         'text_glyphs':r['text_glyphs']['curve'],'bezier_handle_edited':True,'svg_roundtrip_same_preview':True}))
if __name__=='__main__':main()
