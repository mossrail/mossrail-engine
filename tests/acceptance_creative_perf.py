import argparse,json,resource,subprocess,sys,tempfile,time,math
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_creative_perf import run
from mossrail_creative_document import sha
from mossrail_anim3d_stream import pack,unpack
from mossrail_creative_bake import Rays
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
with tempfile.TemporaryDirectory() as t:
    w=Path(t);(w/'tiles').mkdir();rng=np.random.default_rng(181)
    keys=[]
    for i in range(120):
        b=rng.integers(0,256,64*64*4,dtype=np.uint8).tobytes();k=sha(b);(w/'tiles'/k).write_bytes(b);keys.append(k)
    manifest={'size':[32768,32768],'tile_side':64,'tiles':[{'xy':[i%512,i//512],'sha256':keys[(i*11+i//7)%len(keys)]} for i in range(1760)],
              'jobs':4,'cache_bytes':64*64*4*12,'op':'invert'}
    ck=w/'progress';cancel=w/'cancel';seen=[]
    def stop(x,y):
        seen.append(x)
        if x>=384:cancel.touch()
    partial=run(manifest,w,ck,cancel=cancel,progress=stop);assert partial['completed']==384 and not partial['complete']
    cancel.unlink();full=run(manifest,w,ck,cancel=cancel);assert full['complete'] and full['resumed_from']==384
    reference=run(dict(manifest,jobs=1),w,w/'reference');assert reference['result_sha256']==full['result_sha256']
    assert full['logical_rgba_bytes']==2**32 and 0<reference['cache_evictions'] and full['cache_peak_bytes']<=manifest['cache_bytes']
    # Long sequence with actual poses, selectively loaded from compressed verified blocks.
    start=time.perf_counter()
    frames=[{'tick':i,'positions':[[math.sin(i*.01+j)*3,math.cos(i*.007+j),j*.01] for j in range(48)]} for i in range(1200)]
    a0=pack(frames,24);pack_ms=(time.perf_counter()-start)*1000;lat=[]
    for seek in (3,149,211,501,704,1160):
        start=time.perf_counter();assert unpack(a0,seek,10)==frames[seek:seek+10];lat.append((time.perf_counter()-start)*1000)
    anim={'frames':1200,'joints':48,'pack_ms':pack_ms,'seek_p95_ms':float(np.quantile(lat,.95))}
    # Exact BVH plane hit on a dense triangle lattice.
    tris=np.array([[[x,y,0],[x+1,y,0],[x,y+1,0]] for x in range(144) for y in range(144)],dtype=float)
    start=time.perf_counter();rays=Rays(tris,1e-7);build_ms=(time.perf_counter()-start)*1000;lat=[]
    for i in range(128):
        x,y=i,(i*7)%144;start=time.perf_counter()
        hit=rays.cast(np.array([x+.13,y+.23,2.]),np.array([0,0,-1.]),10)
        assert hit and hit[0]==x*144+y and abs(hit[1]-2)<1e-9
        lat.append((time.perf_counter()-start)*1000)
    mesh={'triangles':len(tris),'bvh_build_ms':build_ms,'p95_pick_ms':float(np.quantile(lat,.95)),
          'triangle_tests_vs_exhaustive':[rays.tests,128*len(tris)]}
    assert rays.tests<512
    g=json.loads(subprocess.check_output(['node',str(ROOT/'tests/acceptance_creative_perf_gpu.cjs')],text=True))
    g['physical_vram_bytes']=None
result={'section':150,'raster':full,'cancel_checkpoint_tiles':384,'animation':anim,'mesh':mesh,'gpu':g,
    'observed_peak_rss_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024}
a.evidence.write_text(json.dumps(result,indent=2)+'\n');print(result)
