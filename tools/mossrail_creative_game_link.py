"""Bake Studio layers to native game sprite IDs with content-pinned dependencies."""
import argparse,json,shutil
from pathlib import Path
from PIL import Image
import numpy as np
from mossrail_creative_document import atomic,data,sha,png
from mossrail_creative_rig3d import check
from mossrail_creative_hybrid import integer
from mossrail_creative_api import SDK,stable
CHARS='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz+/'
PROFILES={'desktop':1,'mobile':2,'preview':1}
def project_read(p):
    check(p.is_file() and not p.is_symlink() and p.stat().st_size<=2*1024*1024,'invalid project manifest')
    return json.loads(p.read_text())
def encode(im,palette,pivot,hitbox):
    pixels=np.asarray(im);rows=[]
    # Direct nearest sRGB palette lookup on unique RGB values only; no invented source colors.
    for row in pixels:
        out=[]
        for r,g,b,a in row:
            if a<128:out.append('.');continue
            v=np.array([int(r),int(g),int(b)])
            i=int(np.argmin(np.sum((palette-v)**2,axis=1)))
            out.append(CHARS[i])
        rows.append(''.join(out))
    return {'pivot_point':pivot,'hitbox':hitbox,'frames':[{'pixels':rows,'frame_duration':60}]}
def sync(store,original,runtime,job):
    check(original.resolve()!=runtime.resolve(),'source and runtime must be distinct')
    p=project_read(original/'project.json');copy=p['sprites']
    api=SDK(store);revision,d=api.revision();check(revision is not None,'Studio document is empty')
    selections=job['bindings'];check(1<=len(selections)<=24,'binding quota')
    profile=job['profile'];check(profile in PROFILES,'unknown build profile');factor=PROFILES[profile]
    if not runtime.exists():
        sources=list(original.rglob('*'));check(len(sources)<=2048 and not any(f.is_symlink() for f in sources),'invalid project tree')
        check(sum(f.stat().st_size for f in sources if f.is_file())<=64*1024*1024,'runtime source quota')
        shutil.copytree(original,runtime)
        # Source PNGs (editable and provenance) remain in the authored tree/Studio.
        if (runtime/'art').is_dir():shutil.rmtree(runtime/'art')
    link=runtime/'studio-runtime';link.mkdir(exist_ok=True)
    manifest=link/'manifest.json';prior=json.loads(manifest.read_text()) if manifest.is_file() else {'assets':{}}
    pal=np.array([list(bytes.fromhex(x[1:])) for x in p['palette']],dtype=np.int32)
    check(len(pal) in (16,32,64),'runtime palette is not indexed')
    entries={};changed=[];items={}
    for gid,b in sorted(selections.items()):
        stable(gid);check(gid in copy,'unknown stable game sprite')
        id_=stable(b['layer']);layer=d['sections']['layers'][id_];original_asset=(original/copy[gid]).resolve()
        check(original_asset.is_relative_to(original.resolve()),'runtime source asset must be within project')
        source=project_read(original_asset)
        if 'cels' in source:
            check(len(source['frames'])==1,'this preset supports one primary source pose')
            initial=source['frames'][0]; pivot,hitbox=initial['pivot'],initial['hitbox']
        else:pivot,hitbox=source['pivot_point'],source['hitbox']
        dependencies=[layer['blob'],sha(original_asset.read_bytes()),sha(data(p['palette'])),profile,
                      *[str(k) for k in (pivot,hitbox)]]
        key=sha(data(dependencies));entry=prior['assets'].get(gid,{})
        # Immutable hash-named binaries are written first; manifest/project commit references last.
        name=gid+'-'+key[:24]+'.json';lodname=gid+'-'+key[:24]+'.lod.json';target=link/name;lod_target=link/lodname
        if (entry.get('key')!=key or not target.is_file() or not lod_target.is_file() or
            sha(target.read_bytes())!=entry.get('artifact_sha256') or sha(lod_target.read_bytes())!=entry.get('lod_sha256')):
            im=png(api.store.blob(layer['blob']));check(im.width<=128 and im.height<=128 and 0<=pivot[0]<im.width and 0<=pivot[1]<im.height,'native raster bounds/pivot')
            artifact=encode(im,pal,pivot,hitbox)
            lo=im.resize((max(1,(im.width+factor-1)//factor),max(1,(im.height+factor-1)//factor)),Image.Resampling.NEAREST)
            lod=encode(lo,pal,[min(lo.width-1,pivot[0]//factor),min(lo.height-1,pivot[1]//factor)],hitbox)
            atomic(target,data(artifact));atomic(lod_target,data(lod));changed.append(gid)
        copy[gid]='studio-runtime/'+name
        entries[gid]={'key':key,'layer':id_,'dependencies':dependencies,'artifact':target.name,'artifact_sha256':sha(target.read_bytes()),
            'lod_artifact':lod_target.name,'lod_sha256':sha(lod_target.read_bytes()),'lod_downsample':factor,'pivot':pivot,'collision':hitbox}
    state={'profile':profile,'source_revision':revision,'assets':entries,'rebuilt':changed}
    atomic(runtime/'project.json',data(p));atomic(manifest,data(state))
    return state
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('store',type=Path);a.add_argument('source',type=Path);a.add_argument('runtime',type=Path);a.add_argument('bindings',type=Path);p=a.parse_args()
    try:print(data(sync(p.store,p.source.resolve(),p.runtime.resolve(),project_read(p.bindings))).decode())
    except (ValueError,KeyError,TypeError,OSError) as e:a.exit(2,'MossGameLink: '+str(e)+'\n')
