"""Create the durable cumulative Art Intelligence overlay from vetted files."""
import argparse,gzip,hashlib,io,json,tarfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
LEDGER=ROOT/'docs/MOSSRAIL_ART_INTELLIGENCE_LEDGER.json'
def need(c,m):
    if not c:raise ValueError(m)
def hash(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def member(s):
    p=Path(s);need(p.parts and not p.is_absolute() and '..' not in p.parts,'unsafe path')
    f=ROOT/p;need(f.is_file() and not f.is_symlink() and f.resolve().is_relative_to(ROOT.resolve()),'missing or unsafe file: '+s)
    return f
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('topic',type=int);p.add_argument('base',type=Path);p.add_argument('sha')
    p.add_argument('output',type=Path);p.add_argument('code');p.add_argument('test');p.add_argument('doc')
    p.add_argument('extra',nargs='*');p.add_argument('--partial',action='store_true');a=p.parse_args()
    try:
        need(hash(a.base)==a.sha,'previous archive digest differs')
        ev=f'docs/evidence/art-intelligence/{a.topic}.json';need(json.loads(member(ev).read_text()).get('section')==a.topic,'wrong receipt section')
        paths={a.code,a.test,a.doc,ev,'tools/art_intelligence_checkpoint.py',*a.extra}
        with tarfile.open(a.base) as tar:
            for m in tar:
                need(m.isfile(),'nonregular previous archive member');member(m.name);paths.add(m.name)
        for s in paths:member(s)
        d=json.loads(LEDGER.read_text());row=next(r for r in d['chapters'] if r['id']==a.topic)
        row.update(status='partial' if a.partial else 'validated',code=a.code,test=a.test,documentation=a.doc,evidence=ev)
        ledger=(json.dumps(d,ensure_ascii=False,indent=2)+'\n').encode()
        with a.output.open('xb') as raw,gzip.GzipFile(fileobj=raw,mode='wb',mtime=0,filename='') as z,tarfile.open(fileobj=z,mode='w') as tar:
            for s in sorted(paths):
                f=member(s);b=ledger if f==LEDGER else f.read_bytes();m=tarfile.TarInfo(s);m.size=len(b);m.mode=0o644
                tar.addfile(m,io.BytesIO(b))
        with tarfile.open(a.output) as tar:
            need(sorted(tar.getnames())==sorted(paths),'archive entries differ')
            for m in tar:
                f=member(m.name);need(tar.extractfile(m).read()==(ledger if f==LEDGER else f.read_bytes()),'archive content differs')
        LEDGER.write_bytes(ledger)
        print(json.dumps({'file':a.output.name,'sha256':hash(a.output),'bytes':a.output.stat().st_size,
                          'closed':sum(x['status']=='validated' for x in d['chapters'])}))
    except (ValueError,OSError,StopIteration) as e:p.exit(2,'Art Intelligence checkpoint: '+str(e)+'\n')
