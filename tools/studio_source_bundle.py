"""Build or verify a portable Mossrail source delivery from three pinned layers."""
import argparse,gzip,hashlib,io,json,tarfile
from pathlib import Path,PurePosixPath
PREFIX='pixel-engine-oficina'
SKIP={'.git','__pycache__','build','node_modules','.codex','.agents','.aws'}
def require(x,m):
    if not x:raise ValueError(m)
def digest(data):return hashlib.sha256(data).hexdigest()
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def path(name,prefix):
    p=PurePosixPath(name);require(not p.is_absolute() and '..' not in p.parts,'unsafe member path')
    if prefix:
        require(p.parts and p.parts[0]==PREFIX,'invalid source root')
        p=PurePosixPath(*p.parts[1:])
    require(not any(k in SKIP or k=='.env' or k.endswith(('.jks','.p12','.keystore')) for k in p.parts),'private/cache content is not source')
    return p
def merge(layers):
    files={}
    for i,(p,expect) in enumerate(layers):
        require(sha(p)==expect,'layer checksum differs: '+p.name)
        seen=set()
        with tarfile.open(p) as tar:
            for m in tar:
                k=path(m.name,i==0)
                if m.isdir():continue
                require(m.isfile() and k.parts and k not in seen and m.size<=64*1024*1024,'nonregular, oversized or repeated source member')
                seen.add(k)
                files[str(k)]=(tar.extractfile(m).read(),0o755 if m.mode&0o111 else 0o644)
    return files
def write(files,out):
    require(not out.exists(),'source output already exists')
    order=sorted(files)
    with out.open('xb') as raw,gzip.GzipFile(fileobj=raw,mode='wb',mtime=0,filename='') as z,tarfile.open(fileobj=z,mode='w') as t:
        for k in order:
            b,mode=files[k];i=tarfile.TarInfo(PREFIX+'/'+k);i.size=len(b);i.mode=mode;t.addfile(i,io.BytesIO(b))
    with tarfile.open(out) as t:
        require(t.getnames()==[PREFIX+'/'+k for k in order] and
          all(m.isfile() and (t.extractfile(m).read(),m.mode)==files[str(path(m.name,True))] for m in t),'bundle did not roundtrip')
    return {'file':out.name,'bytes':out.stat().st_size,'sha256':sha(out),'files':len(files)}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--layer',action='append',nargs=2,metavar=('TAR','SHA256'),required=True);a=p.parse_args()
    try:
        require(len(a.layer)==3,'expected base + Studio + Creative archives')
        print(json.dumps(write(merge([(Path(file),checksum) for file,checksum in a.layer]),a.output)))
    except (ValueError,OSError,tarfile.TarError) as e:p.exit(2,'Mossrail source package: '+str(e)+'\n')
