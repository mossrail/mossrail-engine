"""MossUV seams, two channel projections, UDIM packing and explicit overlap audit."""
import argparse,io,subprocess,sys,zipfile
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import decode,encode
from mossrail_creative_uv import run,cut_charts
PLAN='fixtures/studio-grade/mossuv/technical-unwrap.json'
def main():
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path);a=p.parse_args()
    q=subprocess.run([sys.executable,'tools/mossrail_creative_uv.py','--job',PLAN,'--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=12)
    z=zipfile.ZipFile(io.BytesIO(q.stdout));r=decode(z.read('report.json'));d=decode((ROOT/PLAN).read_bytes())
    assert z.testzip() is None and set(z.namelist())=={'report.json','uv-color.png','uv-lightmap.png'}
    color,light=r['channels']
    assert [c['udim_tiles'] for c in r['channels']]==[2,1]
    assert {i['udim'] for i in color['islands']}=={1001,1002}
    for c,goal in [(color,39),(light,22)]:
        assert len(c['islands'])==2 and not c['overlaps'] and .2<c['occupancy']<.5
        assert abs(c['texel_density_min']-goal)<1e-8 and abs(c['texel_density_max']-goal)<1e-8
        assert abs(c['p95_anisotropy']-1)<1e-8
    f=np.array(d['mesh']['triangles'])
    assert len(cut_charts(f,{(1,2)}))==2 and len(cut_charts(f,set()))==1
    assert sum(a['authorized'] for a in r['overlap_audit'])==1
    assert sum(not a['authorized'] for a in r['overlap_audit'])==2
    d['channels'][0]['max_tiles']=1
    try:run(d)
    except ValueError as e:assert 'UDIM budget' in str(e)
    else:raise AssertionError('UDIM exhaustion was accepted.')
    if a.evidence:a.evidence.mkdir(parents=True,exist_ok=True);(a.evidence/'uv-proof.zip').write_bytes(q.stdout)
    sys.stdout.buffer.write(encode({'verified':True,'channels':2,'lscm_udims':2,'lscm_occupancy':color['occupancy'],
              'p95_anisotropy':color['p95_anisotropy'],'target_density':color['texel_density_target'],
              'unauthorized_in_generated':0,'unauthorized_in_negative_audit':2,'uv_budget_rejected':True}))
if __name__=='__main__':main()
