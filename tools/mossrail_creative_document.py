"""Document CAS, migrations, atomic revisions and bounded interchange adapters."""
import argparse,base64,fcntl,hashlib,io,json,os,re,stat,struct,tempfile
from contextlib import contextmanager
from pathlib import Path
from xml.etree import ElementTree as XML
from zipfile import ZipFile,ZipInfo,ZIP_STORED,ZIP_DEFLATED
from PIL import Image
from mossrail_creative_rig3d import check,vec
from mossrail_creative_hybrid import integer
from mossrail_creative_vector import svg_import,svg_export
from mossrail_studio_geometry import gltf

KINDS={'layers','cels','meshes','rigs','graphs','materials','references'}
FORMATS={'png','ora','svg','gltf','obj','gpl','spritesheet','ase'}
HASH=re.compile(r'[a-f0-9]{64}\Z')
ID=re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,63}\Z')
LIM=32*1024*1024
def sha(v):return hashlib.sha256(v).hexdigest()
def data(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def atomic(p,b):
    fd,name=tempfile.mkstemp(prefix='.moss-',dir=p.parent);tmp=Path(name)
    try:
        with os.fdopen(fd,'wb') as f:f.write(b);f.flush();os.fsync(f.fileno())
        os.replace(tmp,p)
        d=os.open(p.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(d)
        finally:os.close(d)
    finally:tmp.unlink(missing_ok=True)
def local_read(p):
    check(not p.is_symlink() and p.is_file() and p.stat().st_size<=LIM,'missing/unsafe/large file')
    return p.read_bytes()

def migrate(d):
    check(isinstance(d,dict),'document object required')
    if d.get('version')==1:
        check(set(d)=={'version','label','items'},'invalid legacy document')
        table={k:{} for k in KINDS}
        for r in d['items']:
            k=r['kind'];i=r['id'];check(k in table and i not in table[k],'legacy ID duplicated')
            table[k][i]={a:b for a,b in r.items() if a not in ('kind','id')}
        d={'version':2,'title':d['label'],'sections':table}
    check(d.get('version')==2 and d.keys()=={'version','title','sections'},'unsupported document version or keys')
    check(isinstance(d['title'],str) and 1<=len(d['title'])<=256,'invalid title')
    sections=d['sections'];check(isinstance(sections,dict) and sections.keys()==KINDS,'invalid document sections')
    for k,s in sections.items():
        check(isinstance(s,dict) and len(s)<=2048,'too many items')
        for i,r in s.items():
            check(ID.fullmatch(i) and isinstance(r,dict) and r.keys()<={'blob','format','metadata','links'} and r.get('format') in FORMATS|{'native'},'invalid native item')
            if 'blob' in r:check(isinstance(r['blob'],str) and HASH.fullmatch(r['blob']),'asset must be hash-addressed')
            if 'metadata' in r:check(isinstance(r['metadata'],dict) and len(data(r['metadata']))<=2*1024*1024,'metadata exceeds budget')
            for edge in r.get('links',[]):
                check(isinstance(edge,list) and len(edge)==2 and edge[0] in sections and edge[1] in sections[edge[0]],'dangling document link')
    check(len(data(d))<=12*1024*1024,'document size budget exceeded')
    return d

class Store:
    def __init__(self,p):
        self.root=Path(p).resolve()
        self.root.mkdir(exist_ok=True)
        (self.root/'blobs').mkdir(exist_ok=True)
        check(not (self.root/'blobs').is_symlink(),'blob store cannot be symlinked')
    @contextmanager
    def lock(self):
        fd=os.open(self.root/'.lock',os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'r+') as stream:
            fcntl.flock(stream,fcntl.LOCK_EX);yield
    def blob(self,k):
        check(HASH.fullmatch(k),'invalid blob hash')
        b=local_read(self.root/'blobs'/k);check(sha(b)==k,'blob integrity failure');return b
    def put(self,b):
        check(len(b)<=LIM,'blob budget exceeded')
        k=sha(b);p=self.root/'blobs'/k
        if p.exists():self.blob(k)
        else:atomic(p,b)
        return k
    def _load(self,k):
        d=migrate(json.loads(self.blob(k)))
        for entries in d['sections'].values():
            for rec in entries.values():
                if 'blob' in rec:self.blob(rec['blob'])
        return d
    def head(self,name='HEAD'):
        p=self.root/name
        if not p.exists():return None
        k=local_read(p).decode().rstrip('\n');check(HASH.fullmatch(k),'invalid revision pointer');return k
    def save(self,doc,expect):
        d=migrate(doc)
        with self.lock():
            prev=self.head();check(prev==expect,'stale revision')
            if prev:self._load(prev)
            for entries in d['sections'].values():
                for r in entries.values():
                    if 'blob' in r:self.blob(r['blob'])
            k=self.put(data(d))
            if prev and prev!=k:atomic(self.root/'PREVIOUS',(prev+'\n').encode())
            atomic(self.root/'HEAD',(k+'\n').encode())
            return k
    def read(self):
        with self.lock():
            k=self.head();check(k is not None,'empty document')
            return k,self._load(k)
    def recover(self):
        with self.lock():
            prev=self.head('PREVIOUS');check(prev is not None,'no previous checkpoint')
            self._load(prev);atomic(self.root/'HEAD',(prev+'\n').encode())
            return prev

def png(raw):
    with Image.open(io.BytesIO(raw),formats=['PNG']) as m:
        check(not m.is_animated and m.width*m.height<=8_000_000,'PNG outside supported scope')
        return m.convert('RGBA')
def enc_png(im):
    out=io.BytesIO();im.save(out,format='PNG');return out.getvalue()
def zip_names(z):
    rows=z.infolist();names=[m.filename for m in rows]
    check(1<=len(rows)<=128 and sum(m.file_size for m in rows)<=LIM and len(names)==len(set(names)),'archive quota or duplicate')
    for m in rows:
        p=Path(m.filename);check(not p.is_absolute() and '..' not in p.parts and not (m.flag_bits&1) and not stat.S_ISLNK(m.external_attr>>16),'unsafe archive member')
    return set(names)
def ora_in(raw,store):
    with ZipFile(io.BytesIO(raw)) as z:
        names=zip_names(z);check({'mimetype','stack.xml'}<=names and z.read('mimetype')==b'image/openraster','invalid ORA signature')
        x=z.read('stack.xml');check(len(x)<=65536 and b'<!' not in x,'unsupported ORA XML')
        root=XML.fromstring(x);check(root.tag=='image' and len(root)==1 and root[0].tag=='stack','invalid ORA layout')
        W,H=int(root.attrib['w']),int(root.attrib['h']);integer(W,1,4096);integer(H,1,4096);check(W*H<=8_000_000,'ORA pixel budget')
        levels=[]
        for n in root[0]:
            a=n.attrib
            check(n.tag=='layer' and len(n)==0 and a.get('composite-op','svg:src-over')=='svg:src-over' and a['src'] in names,
                  'unsupported nested or non-source-over layer')
            b=z.read(a['src']);im=png(b)
            x,y=int(a.get('x',0)),int(a.get('y',0));op=float(a.get('opacity',1))
            check(-8192<=x<=8192 and -8192<=y<=8192 and 0<=op<=1 and a.get('visibility','visible') in ('visible','hidden'),'invalid layer params')
            levels.append({'name':a.get('name','Layer'),'blob':store.put(b),'offset':[x,y],'opacity':op,'visible':a.get('visibility','visible')=='visible'})
        check(1<=len(levels)<=60,'ORA layer quota')
        return {'size':[W,H],'layers':levels}
def ora_out(d,store):
    W,H=d['size'];integer(W,1,4096);integer(H,1,4096); check(W*H<=8_000_000 and 1<=len(d['layers'])<=60,'invalid ORA output')
    root=XML.Element('image',w=str(W),h=str(H));s=XML.SubElement(root,'stack')
    sink=io.BytesIO();im=Image.new('RGBA',(W,H));layers=[]
    with ZipFile(sink,'w',ZIP_DEFLATED) as z:
        z.writestr(ZipInfo('mimetype'),b'image/openraster',compress_type=ZIP_STORED)
        for i,L in enumerate(d['layers']):
            name=f'data/layer{i:03d}.png';b=store.blob(L['blob']);piece=png(b);z.writestr(ZipInfo(name),b,compress_type=ZIP_DEFLATED)
            x,y=L['offset']; op=L['opacity'];check(type(x) is int and type(y) is int and 0<=op<=1,'invalid layer properties')
            XML.SubElement(s,'layer',{'name':L['name'],'src':name,'x':str(x),'y':str(y),'opacity':str(op),
                            'visibility':'visible' if L['visible'] else 'hidden','composite-op':'svg:src-over'})
            if L['visible']:
                if op!=1:piece.putalpha(piece.getchannel('A').point(lambda x:int(round(x*op))))
                layers.append((piece,(x,y)))
        for piece,at in reversed(layers):im.alpha_composite(piece,at)
        z.writestr(ZipInfo('stack.xml'),XML.tostring(root,encoding='utf-8'),compress_type=ZIP_DEFLATED)
        z.writestr(ZipInfo('mergedimage.png'),enc_png(im),compress_type=ZIP_DEFLATED)
    return sink.getvalue()
def obj_read(raw):
    v=[];uv=[];rows=[];tri=[];mp={}
    for line in raw.decode('utf-8').splitlines():
        t=line.split('#',1)[0].split()
        if not t:continue
        if t[0]=='v':v.append(vec([float(x) for x in t[1:]],3))
        elif t[0]=='vt':uv.append(vec([float(x) for x in t[1:]],2))
        elif t[0]!='f':check(t[0] in ('g','o','s','usemtl','mtllib','vn'),'unsupported OBJ statement')
        else:
            check(len(t)==4,'OBJ requires triangulated faces');face=[]
            for k in t[1:]:
                q=k.split('/');a=int(q[0]);b=int(q[1]) if len(q)>1 and q[1] else 0
                check(0<a<=len(v) and 0<=b<=len(uv),'unsupported OBJ index')
                if (a,b) not in mp:mp[a,b]=len(rows);rows.append((v[a-1],uv[b-1] if b else [0,0]))
                face.append(mp[a,b])
            check(len(set(face))==3,'degenerate OBJ index')
            tri.append(face)
        check(len(v)<=8192 and len(uv)<=8192 and len(tri)<=4096,'OBJ exceeds budget')
    check(tri,'OBJ contains no faces')
    return {'positions':[q[0] for q in rows],'uv':[q[1] for q in rows],'triangles':tri}
def obj_write(m):
    return ('\n'.join(['v '+' '.join(map(str,v)) for v in m['positions']]+['vt '+' '.join(map(str,v)) for v in m['uv']]+
                     ['f '+' '.join(f'{k+1}/{k+1}' for k in f) for f in m['triangles']])+'\n').encode()
def gltf_read(raw):
    d=json.loads(raw);check(d.get('asset',{}).get('version')=='2.0' and len(d['buffers'])==len(d['meshes'])==1,'unsupported embedded glTF')
    check(d.get('nodes')==[{'mesh':0}] and d.get('scenes')==[{'nodes':[0]}] and d.get('scene',0)==0 and not d.get('animations') and not d.get('skins'),'unsupported glTF scene transform or animation')
    b=d['buffers'][0];header='data:application/octet-stream;base64,';check(b['uri'].startswith(header),'glTF external buffers unsupported')
    buf=base64.b64decode(b['uri'][len(header):],validate=True);check(len(buf)==b['byteLength']<=LIM,'invalid buffer length')
    def unpack(idx,kind,expected,fmt,c):
        a=d['accessors'][idx];q=d['bufferViews'][a['bufferView']]
        check(a['type']==kind and a['componentType']==expected and not a.get('sparse') and q['buffer']==0 and 'byteStride' not in q,'unsupported accessor')
        n=integer(a['count'],1,12288);off=q.get('byteOffset',0)+a.get('byteOffset',0);size=struct.calcsize(fmt)*c*n
        check(0<=off<=off+size<=len(buf) and size+a.get('byteOffset',0)<=q['byteLength'],'glTF buffer bounds')
        return [list(x) for x in struct.iter_unpack('<'+fmt*c,buf[off:off+size])]
    v=[];uv=[];faces=[]
    for p in d['meshes'][0]['primitives']:
        check(p.get('mode',4)==4,'glTF primitive is not triangles');a=p['attributes'];base=len(v)
        x=unpack(a['POSITION'],'VEC3',5126,'f',3);y=unpack(a['TEXCOORD_0'],'VEC2',5126,'f',2)
        check(len(x)==len(y),'glTF UV count mismatch');v.extend(vec(q,3) for q in x);uv.extend(vec(q,2) for q in y)
        idx=[q[0] for q in unpack(p['indices'],'SCALAR',5123,'H',1)]
        check(len(idx)%3==0 and all(i<len(x) for i in idx),'glTF indices out of bounds')
        faces.extend([[k+base for k in idx[j:j+3]] for j in range(0,len(idx),3)])
    check(len(v)<=8192 and 0<len(faces)<=4096,'glTF mesh quota')
    return {'positions':v,'uv':uv,'triangles':faces}
def palette(raw):
    lines=raw.decode('utf-8').splitlines();check(lines and lines[0]=='GIMP Palette','unsupported palette')
    colors=[]
    for line in lines[1:]:
        if not line.strip() or line.startswith(('#','Name:','Columns:')):continue
        c=line.split()[:3];check(len(c)==3,'short palette row');colors.append([integer(int(x),0,255) for x in c])
    check(1<=len(colors)<=256,'invalid palette size');return {'colors':colors}
def ingest(fmt,raw,store):
    if fmt=='ase':
        from mossrail_creative_ase import read
        return read(raw,store.put)
    if fmt=='png':m=png(raw);return {'size':list(m.size)}
    if fmt=='ora':return ora_in(raw,store)
    if fmt=='svg':return svg_import(raw)
    if fmt=='obj':return obj_read(raw)
    if fmt=='gltf':return gltf_read(raw)
    if fmt=='gpl':return palette(raw)
    if fmt=='spritesheet':
        d=json.loads(raw);im=png(store.blob(d['texture']));W,H=im.size
        check(1<=len(d['frames'])<=512,'sheet has invalid frame count')
        for r in d['frames']:
            x,y,w,h=r['rect'];integer(x,0,W-1);integer(y,0,H-1);integer(w,1,W-x);integer(h,1,H-y)
            integer(r['ms'],1,60000)
        return d
    raise ValueError('unknown format')
def emit(fmt,meta,store):
    if fmt=='ase':
        from mossrail_creative_ase import write
        return write(meta,store.blob)
    if fmt=='ora':return ora_out(meta,store)
    if fmt=='obj':return obj_write(meta)
    if fmt=='gltf':return gltf(meta)
    if fmt=='svg':return svg_export(meta['size'],meta['draws'],meta.get('text',[]))
    if fmt=='gpl':return ('GIMP Palette\nName: Mossrail\n'+'\n'.join(' '.join(map(str,p)) for p in meta['colors'])+'\n').encode()
    if fmt=='spritesheet':return data(meta)
    if fmt=='png':return store.blob(meta['blob'])
    raise ValueError('unknown format')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('store',type=Path);p.add_argument('verb',choices=['put','import','export','save','read','recover'])
    p.add_argument('file',type=Path,nargs='?');p.add_argument('--format',choices=sorted(FORMATS));p.add_argument('--expect');p.add_argument('--metadata',type=Path);a=p.parse_args()
    try:
        s=Store(a.store)
        if a.verb=='put':result={'blob':s.put(local_read(a.file))}
        elif a.verb=='import':
            raw=local_read(a.file);m=ingest(a.format,raw,s);result={'format':a.format,'blob':s.put(raw),'metadata':m}
        elif a.verb=='export':
            raw=emit(a.format,json.loads(local_read(a.metadata)),s)
            with a.file.open('xb') as f:f.write(raw)
            result={'sha256':sha(raw)}
        elif a.verb=='save':result={'revision':s.save(json.loads(local_read(a.file)),a.expect)}
        elif a.verb=='recover':result={'revision':s.recover()}
        else:k,d=s.read();result={'revision':k,'document':d}
        print(data(result).decode())
    except (ValueError,TypeError,KeyError,AttributeError,OSError,XML.ParseError) as e:p.exit(2,'MossDocument: '+str(e)+'\n')
