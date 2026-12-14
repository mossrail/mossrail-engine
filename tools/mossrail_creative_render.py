"""MossRender local offscreen profile launcher."""
import argparse,json,os,re,subprocess,tempfile
from pathlib import Path
from mossrail_creative_rig3d import vec,check

WORKER=Path(__file__).resolve().parent/'creative-studio/blender/render_worker.py'
def ident(k):return isinstance(k,str) and re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,31}',k)
def n(x,a,b):
    check(type(x) in (int,float) and a<=x<=b,'invalid scene parameter')
def integer(x,a,b):
    check(type(x) is int and a<=x<=b,'invalid render parameter')
def rgb(v):
    vec(v,3);check(all(0<=x<=1 for x in v),'invalid linear color')
def inspect(d):
    check(isinstance(d,dict) and d.keys()=={'size','transparent','world','exposure','objects','lights','cameras','profiles'},'invalid render job')
    w,h=d['size'];integer(w,16,512);integer(h,16,512);check(type(d['transparent']) is bool,'invalid film alpha')
    rgb(d['world']);n(d['exposure'],-5,5)
    check(1<=len(d['objects'])<=32 and 1<=len(d['cameras'])<=8 and 1<=len(d['lights'])<=8 and 1<=len(d['profiles'])<=5,'scene quota')
    for kind in ('objects','cameras','profiles'):
        ids=[x['id'] for x in d[kind]];check(all(ident(k) for k in ids) and len(ids)==len(set(ids)),'invalid or duplicate ID')
    for o in d['objects']:
        verts=o['vertices'];tri=o['triangles']
        check(3<=len(verts)<=8192 and 1<=len(tri)<=16384,'mesh quota')
        [vec(v,3) for v in verts]
        for t in tri:check(len(t)==3 and all(type(i) is int and 0<=i<len(verts) for i in t) and len(set(t))==3,'invalid triangle')
        rgb(o['base'])
        for k in ('alpha','metallic','roughness'):n(o[k],0,1)
        n(o['emission'],0,20)
    for c in d['cameras']:
        p,t=[vec(c[k],3) for k in ('position','target')];check(p!=t and c['kind'] in ('ORTHO','PERSP'),'invalid camera');n(c['lens'],.1,250)
    for l in d['lights']:
        p,t=[vec(l[k],3) for k in ('position','target')];check(p!=t,'invalid light target')
        rgb(l['rgb']);n(l['energy'],0,10000);n(l['radius'],.01,20)
    for q in d['profiles']:
        check(q['kind'] in ('raster','trace') and any(c['id']==q['camera'] for c in d['cameras']) and type(q['denoise']) is bool,'unknown profile')
        check(isinstance(q.get('hidden',[]),list) and set(q.get('hidden',[]))<={o['id'] for o in d['objects']},'unknown hidden object')
        integer(q['samples'],1,64);check(not q['denoise'] or q['kind']=='trace','raster does not support this denoiser')
    check(w*h*sum(r['samples'] for r in d['profiles'])<=8_000_000,'sample budget exceeded')
def render(d,out):
    inspect(d)
    with tempfile.TemporaryDirectory(prefix='mossrender-') as tmp:
        tmp=Path(tmp);src=tmp/'job.json'
        src.write_text(json.dumps(d,allow_nan=False));out.mkdir()
        cp=subprocess.run(['/usr/bin/blender','--background','--factory-startup','--disable-autoexec','--threads','2','--python-exit-code','70','--python',str(WORKER),'--',str(src),str(out)],
            cwd=tmp,capture_output=True,stdin=subprocess.DEVNULL,timeout=75,env={
            'PATH':'/usr/bin:/bin','LC_ALL':'C.UTF-8','HOME':str(tmp),'EGL_PLATFORM':'surfaceless','LIBGL_ALWAYS_SOFTWARE':'1','MESA_SHADER_CACHE_DISABLE':'true','OMP_NUM_THREADS':'2'})
        if cp.returncode or not (out/'receipt.json').is_file():
            raise ValueError((cp.stdout+cp.stderr).decode(errors='replace')[-3000:])
        result=json.loads((out/'receipt.json').read_text())
        log=cp.stdout.decode(errors='replace')
        for r in result['profiles']:
            token=r['id'];start=log.find('MOSS_PROFILE_START '+token+'\n')
            end=log.find('MOSS_PROFILE_END '+token+'\n',start)
            peaks=re.findall(r'Peak\s+([\d.]+)M',log[start:end]) if start>=0 and end>start else []
            r['blender_allocator_peak_mib']=max(map(float,peaks),default=None)
        (out/'receipt.json').write_text(json.dumps(result,indent=2)+'\n')
        return result
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    try:
        check(a.input.stat().st_size<8*1024*1024,'scene too large')
        print(json.dumps(render(json.loads(a.input.read_text()),a.output.resolve())))
    except (ValueError,KeyError,TypeError,OSError,subprocess.TimeoutExpired) as e:p.exit(2,'MossRender: '+str(e)+'\n')
