"""Deterministically merge base Mossrail source with an Art Intelligence overlay."""
import argparse,gzip,hashlib,io,json,tarfile
from pathlib import Path

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(t,prefix):
    out={}
    for m in t:
        if not m.isfile():raise ValueError('archive must contain regular files only')
        path=m.name;parts=Path(path).parts
        if not parts or path.startswith('/') or '..' in parts or str(Path(path))!=path or m.size>32*1024*1024:raise ValueError('unsafe archive entry')
        if prefix and not path.startswith(prefix):raise ValueError('incorrect archive root')
        p=path[len(prefix):]
        if not p or p in out:raise ValueError('duplicate archive entry')
        out[p]=m
    return out
def merge(base,bsha,over,osha,out):
    if sha(base)!=bsha or sha(over)!=osha:raise ValueError('input archive SHA mismatch')
    pre='pixel-engine-oficina/'
    with tarfile.open(base) as a,tarfile.open(over) as b:
        A=read(a,pre);B=read(b,'');expected={}
        with out.open('xb') as raw,gzip.GzipFile(fileobj=raw,mode='wb',mtime=0,filename='') as f,tarfile.open(fileobj=f,mode='w') as dest:
            for k in sorted(A.keys()|B.keys()):
                source,m=(b,B[k]) if k in B else (a,A[k]);data=source.extractfile(m).read()
                x=tarfile.TarInfo(pre+k);x.mode=m.mode&0o755;x.size=len(data)
                dest.addfile(x,io.BytesIO(data));expected[k]=hashlib.sha256(data).hexdigest()
    with tarfile.open(out) as t:
        entries=read(t,pre)
        if entries.keys()!=expected.keys() or any(hashlib.sha256(t.extractfile(v).read()).hexdigest()!=expected[k] for k,v in entries.items()):raise ValueError('bundle roundtrip differs')
    return {'file':out.name,'entries':len(expected),'sha256':sha(out),'bytes':out.stat().st_size}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('base',type=Path);p.add_argument('base_sha');p.add_argument('overlay',type=Path);p.add_argument('overlay_sha');p.add_argument('out',type=Path);a=p.parse_args()
    try:print(json.dumps(merge(a.base,a.base_sha,a.overlay,a.overlay_sha,a.out)))
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Mossrail source: '+str(e)+'\n')
