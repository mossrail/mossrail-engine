"""Local deterministic approved bundle with content-addressed deduplication."""
import io,json,zipfile
from mossrail_document import sha
from mossrail_asset_cache import valid_suffix
def need(ok,msg):
    if not ok:raise ValueError(msg)
def bundle(report,fetch):
    approved={r['id']:r for r in report['entries'] if r['approved'] is True}
    need(1<=len(approved)<=512,'No approved assets or batch too large.')
    entries=[];objects={};visited=set();active=set();total=0
    def visit(name):
        if name in visited:return
        need(name not in active,'Cyclic approval dependencies.')
        active.add(name)
        for x,key in approved[name]['deps'].items():
            need(x in approved and approved[x]['key']==key,'Approval missing for referenced dependency.')
            visit(x)
        active.remove(name);visited.add(name)
    for name in sorted(approved):
        visit(name); r=approved[name]; c=fetch(r['key']); artifacts={a['suffix']:a for a in r['artifacts']}
        need(c is not None and c['meta']==r['metadata'] and c['artifacts'].keys()==artifacts.keys(),'Invalid cached recipe.')
        refs=[]
        for suffix,a in sorted(artifacts.items()):
            b=c['artifacts'][suffix];h=sha(b)
            need(valid_suffix(suffix) and h==a['sha256'] and len(b)==a['bytes'],'Cached artifact disagrees with approval.')
            if h not in objects:total+=len(b);objects[h]=b
            need(total<64*1024*1024,'Bundle quota exceeded.')
            refs.append({**a,'path':'objects/'+h})
        entries.append({**{k:r[k] for k in ('id','key','source_sha256','origin','license','author','deps','version','variant_of')},'artifacts':refs})
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w',compression=zipfile.ZIP_STORED,allowZip64=False) as out:
        def add(path,b):
            info=zipfile.ZipInfo(path,(1980,1,1,0,0,0));info.create_system=3;info.external_attr=0o100644<<16;out.writestr(info,b)
        m=json.dumps({'schema':'mossrail.studio-asset-bundle/v1','entries':entries},sort_keys=True,separators=(',',':')).encode()
        need(len(m)<4*1024*1024 and len(m)+total<64*1024*1024,'Bundle manifest too large.')
        add('manifest.json',m)
        for key,b in sorted(objects.items()): add('objects/'+key,b)
    need(data.tell()<=64*1024*1024,'Bundle exceeds quota.')
    return data.getvalue()
