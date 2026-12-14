"""Studio asset catalog with pinned recipes, offline search and approved export."""
import argparse,sys
from pathlib import Path
from mossrail_asset_build import build
from mossrail_asset_cache import Cache
from mossrail_document import Workspace,address,decode,encode,write_new
from mossrail_studio_asset_catalog import catalog
from mossrail_studio_asset_search import search
from mossrail_studio_asset_bundle import bundle
ROOT=Path(__file__).resolve().parents[1]
def pipeline(root,plan,annotations,cache,prior=None,query=None,out=None,package=None):
    base=Path(root).resolve(strict=True);bad=address(cache); outputs=[address(p) for p in (out,package) if p is not None]
    if any(p[:len(bad)]==bad for p in outputs) or len(set(map(tuple,outputs)))!=len(outputs):raise ValueError('Invalid publication paths.')
    with Workspace(base,ROOT/'build/engine',read_only=not (out or package)) as w:
        ann=decode(w.read(annotations,512*1024)[0]);before=decode(w.read(prior,4*1024*1024)[0]) if prior else None
        result=build(w,base,plan,cache,max_entries=512); cat=catalog(result['entries'],ann,before)
        hits=search(cat['entries'],query) if query is not None else None
        if package:
            with Cache(str(base.joinpath(*bad))) as store:packed=bundle(cat,store.get)
            with w.file(package) as (fd,name):write_new(fd,name,packed,replace=False)
        if out:
            with w.file(out) as (fd,name):write_new(fd,name,encode(cat),replace=False)
        return {**cat,'build':{r['id']:r['cache_hit'] for r in result['entries']},'search':hits}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--workspace',type=Path,default=ROOT)
    for f in ('plan','annotations','cache'):p.add_argument('--'+f,required=True)
    for f in ('prior','query','out','package'):p.add_argument('--'+f)
    a=p.parse_args()
    sys.stdout.buffer.write(encode(pipeline(a.workspace,a.plan,a.annotations,a.cache,a.prior,a.query,a.out,a.package)))
