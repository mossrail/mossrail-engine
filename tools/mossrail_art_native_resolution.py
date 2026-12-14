"""Art Intelligence §156: native pixels, exact integer preview and pivot."""
import argparse,io,json,math
from pathlib import Path
from PIL import Image
import numpy as np
from mossrail_art_grid import analyze,need,png,sha,rawzip

def dims(x,n,lo,hi):
    return type(x) is list and len(x)==n and all(type(v) is int and lo<=v<=hi for v in x)
def normalize(a,profile):
    need(a.ndim==3 and a.dtype==np.uint8 and a.shape[2]==4,'expected RGBA')
    native=profile['size'];phase=profile['origin'];k=profile['step'];pivot=profile['pivot_source'];unit=profile['pixels_per_unit'];scale=profile.get('preview_scale',4)
    need(dims(native,2,1,2048) and dims(phase,2,0,2048) and dims(pivot,2,0,4096),'invalid native feature coordinates')
    need(type(unit) in (int,float) and math.isfinite(unit) and .01<=unit<=4096 and type(k) is int and 1<=k<=64 and type(scale) is int and 1<=scale<=8,'invalid scale or unit')
    w,h=native;x,y=phase
    need(x+w*k<=a.shape[1] and y+h*k<=a.shape[0] and w*h*scale*scale<=8_000_000,'native rectangle or preview exceeds bounds')
    px,py=pivot
    need(x<=px<=x+w*k and y<=py<=y+h*k and (px-x)%k==0 and (py-y)%k==0,'pivot must map to native cell edges')
    crop=a[y:y+h*k,x:x+w*k]
    view=crop.reshape(h,k,w,k,4)
    sample=crop[::k,::k].copy()
    if np.array_equal(view,np.broadcast_to(sample[:,None,:,None,:],view.shape)):
        result=sample;method='exact_integer_nearest'
    else:
        msg,rebuild,_=analyze(a)
        need(rebuild is not None and msg['crop'][:2]==phase and msg['native_size']==native and all(v['step']==k for v in msg['axes']),
             'cannot certify the requested reconstruction; review the source lattice')
        result=rebuild;method='reconstructed_rgba_median'
    preview=np.repeat(np.repeat(result,scale,0),scale,1)
    return {'native_size':native,'source_origin':phase,'source_step':k,'pixels_per_unit':unit,
        'world_size':[w/unit,h/unit],'native_pivot':[(px-x)//k,(py-y)//k],'preview_scale':scale,'method':method},result,preview

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('job',type=Path);p.add_argument('output',type=Path);p.add_argument('--apply',action='store_true');a=p.parse_args()
    try:
        j=json.loads(a.job.read_text());need(a.source.stat().st_size<=24*1024*1024,'source byte budget')
        raw=a.source.read_bytes();need(sha(raw)==j['expect'] and isinstance(j['asset'],str) and 0<len(j['asset'])<=64,'bad asset ID or stale revision')
        with Image.open(io.BytesIO(raw)) as f:
            need(f.width*f.height<=2_000_000 and not f.is_animated and not f.info.get('icc_profile'),'unsupported dimensions, frames or color profile')
            im=np.asarray(f.convert('RGBA'))
        report,b,preview=normalize(im,j)
        image=png(b);files={'preview.png':png(preview),'candidate.png':image}
        if a.apply:files.update({'native.png':image,'original':raw})
        report.update(operation='art.156',asset=j['asset'],before=sha(raw),after=sha(image),status='applied' if a.apply else 'candidate',
                      original_in_bundle=a.apply)
        w,h=report['native_size']
        if w<=128 and h<=128:
            files['workbench.json']=json.dumps({'schema':'mossrail.creative-core/v1','workspace':'2d','active':'native',
                'documents':{'native':{'type':'MossCanvas','w':w,'h':h,'rgba':b.ravel().tolist()}}}).encode()
        files['manifest.json']=json.dumps(report,ensure_ascii=False,indent=2).encode();rawzip(a.output,files)
        print(json.dumps(report,ensure_ascii=False))
    except (ValueError,TypeError,OSError,KeyError) as e:p.exit(2,'Art Native Resolution: '+str(e)+'\n')
if __name__=='__main__':main()
