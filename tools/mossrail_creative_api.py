"""Headless agent SDK for creative edits, spatial queries and revision control."""
import argparse,base64,copy,re
from pathlib import Path
import numpy as np
from PIL import Image
from mossrail_creative_document import Store,KINDS,ID,atomic,data,png,enc_png,sha
from mossrail_creative_hybrid import integer
from mossrail_creative_rig3d import fk,vec,check,norm
from mossrail_document import decode,Fault

OPS={
 'create-layer':('id','size'),'pixel':('id','xy','rgba'),'region':('id','box','rgba'),
 'layer':('id','name','visible','opacity'),'create-mesh':('id','vertices','faces'),
 'vertex':('id','vertex','position'),'create-rig':('id','bones'),
 'bone':('id','bone','rotation'),'create-frame':('id','layer','ms'),
 'frame':('id','layer','ms')}
def err(ok,msg):
    if not ok:raise Fault('MOSS_ART_INVALID',msg)
def stable(s):
    err(isinstance(s,str) and ID.fullmatch(s) is not None,'invalid stable ID');return s
def color(v):
    vec(v,4);return [integer(a,0,255) for a in v]
def rect(box,A):
    x,y,w,h=box;integer(x,0,A.shape[1]-1);integer(y,0,A.shape[0]-1)
    integer(w,1,A.shape[1]-x);integer(h,1,A.shape[0]-y)
    return x,y,w,h
def schema():
    rule={
      'id':{'type':'string','pattern':ID.pattern[:-2]+'$'},'vertex':{'type':'string'},'bone':{'type':'string'},
      'name':{'type':'string','maxLength':80},'visible':{'type':'boolean'},'opacity':{'type':'number','minimum':0,'maximum':1},
      'ms':{'type':'integer','minimum':1,'maximum':60000},'layer':{'type':'string'},
      'vertices':{'type':'object','maxProperties':10000,'additionalProperties':{'type':'array','minItems':3,'maxItems':3,'items':{'type':'number'}}},
      'faces':{'type':'array','maxItems':20000,'items':{'type':'array','minItems':3,'maxItems':3,'items':{'type':'string'}}},
      'bones':{'type':'array','minItems':1,'maxItems':512,'items':{'type':'object','required':['id','offset']}}}
    for k,n in {'size':2,'xy':2,'rgba':4,'box':4,'position':3,'rotation':4}.items():
        rule[k]={'type':'array','minItems':n,'maxItems':n,'items':{'type':'number' if k in ('position','rotation') else 'integer'}}
    return {'$schema':'https://json-schema.org/draft/2020-12/schema','title':'Mossrail artistic transaction','type':'object',
        'required':['expect','operations'],'additionalProperties':False,
        'properties':{'expect':{'type':['string','null']},'dry_run':{'type':'boolean'},'preview':{'type':'string'},
          'operations':{'type':'array','maxItems':128,'minItems':1,'items':{'oneOf':[
              {'type':'object','required':['op',*ks],'additionalProperties':False,
               'properties':{'op':{'const':op},**{k:rule[k] for k in ks}}} for op,ks in OPS.items()]}}}}
def item(meta,links=None):
    return {'format':'native','metadata':meta,'links':links or []}

class SDK:
    def __init__(self,root):self.store=Store(root)
    def revision(self):
        try:return self.store.read()
        except ValueError as e:
            if str(e)!='empty document':raise
            return None,{'version':2,'title':'Mossrail Agent Studio','sections':{k:{} for k in KINDS}}
    def transaction(self,request):
        err(isinstance(request,dict) and {'expect','operations'}<=request.keys()<={'expect','operations','dry_run','preview'} and
            type(request.get('dry_run',False)) is bool,'invalid transaction envelope')
        head,doc=self.revision()
        if request['expect']!=head:raise Fault('MOSS_ART_CONFLICT','stale document revision',actual=head)
        project=copy.deepcopy(doc);s=project['sections'];images={};old={};touched=set()
        commands=request['operations'];err(isinstance(commands,list) and 1<=len(commands)<=128,'batch quota')
        def layer(id_):
            err(id_ in s['layers'],'unknown layer')
            if id_ not in images:
                p=png(self.store.blob(s['layers'][id_]['blob']))
                check(p.width*p.height<=512*512,'editable raster size limit')
                images[id_]=np.array(p)
                old[id_]=images[id_].copy()
            return images[id_]
        for op in commands:
            verb=op['op'];err(verb in OPS and set(op)=={'op',*OPS[verb]},'unknown operation or incorrect keys')
            id_=stable(op['id'])
            if verb=='create-layer':
                err(id_ not in s['layers'],'layer ID exists')
                w,h=op['size'];integer(w,1,512);integer(h,1,512)
                images[id_]=np.zeros((h,w,4),np.uint8);old[id_]=images[id_].copy()
                s['layers'][id_]=item({'size':[w,h],'name':id_,'visible':True,'opacity':1})
                s['layers'][id_]['format']='png';touched.add(('layers',id_))
            elif verb in ('pixel','region'):
                im=layer(id_); x,y,w,h=rect([*op['xy'],1,1] if verb=='pixel' else op['box'],im)
                im[y:y+h,x:x+w]=color(op['rgba']);touched.add(('layers',id_))
            elif verb=='layer':
                layer(id_);n=op['name'];v=op['visible'];a=op['opacity']
                err(isinstance(n,str) and 1<=len(n)<=80 and type(v) is bool and type(a) in (float,int) and 0<=a<=1,'invalid layer settings')
                s['layers'][id_]['metadata'].update(name=n,visible=v,opacity=a);touched.add(('layers',id_))
            elif verb=='create-mesh':
                err(id_ not in s['meshes'],'mesh ID exists')
                v=op['vertices'];faces=op['faces'];err(3<=len(v)<=10000 and 1<=len(faces)<=20000,'invalid mesh topology size')
                for k,p in v.items():stable(k);vec(p,3)
                for f in faces:err(len(f)==3 and len(set(f))==3 and all(x in v for x in f),'invalid vertex reference')
                s['meshes'][id_]=item({'vertices':v,'faces':faces});touched.add(('meshes',id_))
            elif verb=='vertex':
                v=s['meshes'][id_]['metadata']['vertices'];k=stable(op['vertex']);err(k in v,'unknown vertex')
                v[k]=vec(op['position'],3);touched.add(('meshes',id_))
            elif verb=='create-rig':
                err(id_ not in s['rigs'],'rig ID exists')
                b=op['bones'];[stable(q['id']) for q in b];fk(b,{})
                s['rigs'][id_]=item({'bones':b,'rotation':{}});touched.add(('rigs',id_))
            elif verb=='bone':
                r=s['rigs'][id_]['metadata'];q=vec(op['rotation'],4);err(norm(q)>1e-10,'zero quaternion')
                r['rotation'][stable(op['bone'])]=q;fk(r['bones'],r['rotation']);touched.add(('rigs',id_))
            elif verb in ('create-frame','frame'):
                new=verb=='create-frame';err((id_ not in s['cels'])==new,'frame existence mismatch')
                target=stable(op['layer']);err(target in s['layers'],'frame layer is missing')
                s['cels'][id_]=item({'duration_ms':integer(op['ms'],1,60000)},[['layers',target]]);touched.add(('cels',id_))
        images_out={};diff=[]
        for id_,a in images.items():
            if ('layers',id_) not in touched:continue
            b=enc_png(Image.fromarray(a));k=sha(b);images_out[k]=b;s['layers'][id_]['blob']=k
        for sect,key in sorted(touched):
            left=doc['sections'][sect].get(key);right=s[sect][key]
            row={'section':sect,'id':key,'before':sha(data(left)) if left is not None else None,'after':sha(data(right))}
            if sect=='layers':
                a=images[key];q=np.argwhere(np.any(a!=old[key],axis=2))
                row.update(changed_pixels=len(q),bbox=[int(q[:,1].min()),int(q[:,0].min()),int(q[:,1].max()+1),int(q[:,0].max()+1)] if len(q) else None)
            diff.append(row)
        previews={}
        if 'preview' in request:
            i=stable(request['preview']);A=layer(i)
            check(A.shape[0]*A.shape[1]<=128*128,'preview exceeds agent budget')
            previews={'rgba_sha256':sha(A.tobytes()),'png_base64':base64.b64encode(enc_png(Image.fromarray(A))).decode()}
            if re.fullmatch('[a-z][a-z0-9-]{0,31}',i) and i not in ('constructor','prototype'):
                previews['workbench']={'schema':'mossrail.creative-core/v1','workspace':'2d','active':i,
                     'documents':{i:{'type':'MossCanvas','w':A.shape[1],'h':A.shape[0],'rgba':A.ravel().tolist()}}}
        dry=request.get('dry_run',False);out=sha(data(project))
        if not dry:
            for b in images_out.values():self.store.put(b)
            try:out=self.store.save(project,head)
            except ValueError as e:
                if str(e)=='stale revision':raise Fault('MOSS_ART_CONFLICT','competing transaction committed first') from e
                raise
        return {'dry_run':dry,'base':head,'revision':out,'diff':diff,'preview':previews}
    def query(self,section,key,box):
        k=stable(key);head,d=self.revision();r=d['sections'][section][k]
        if section=='layers':
            im=np.asarray(png(self.store.blob(r['blob'])));x,y,w,h=rect(box,im)
            check(w*h<=16384,'query pixel quota')
            values=im[y:y+h,x:x+w]
            return {'revision':head,'bbox':box,'hash':sha(values.tobytes()),'opaque':int(np.sum(values[:,:,3]>0))}
        b=vec(box,6);err(all(a<=c for a,c in zip(b,b[3:])),'invalid spatial bounds')
        if section=='meshes':pos=r['metadata']['vertices']
        elif section=='rigs':
            m=r['metadata'];pos={k:p[0] for k,p in fk(m['bones'],m['rotation']).items()}
        else:raise Fault('MOSS_ART_INVALID','section is not spatial')
        return {'revision':head,'ids':sorted(i for i,p in pos.items() if all(a<=x<=z for a,x,z in zip(b,p,b[3:])))}
    def rollback(self,expect):
        with self.store.lock():
            if self.store.head()!=expect:raise Fault('MOSS_ART_CONFLICT','rollback revision is stale')
            prev=self.store.head('PREVIOUS');err(prev is not None,'no previous revision')
            self.store._load(prev);atomic(self.store.root/'HEAD',(prev+'\n').encode());return prev

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('store',type=Path);p.add_argument('action',choices=['schema','batch','query','rollback'])
    p.add_argument('request',type=Path,nargs='?');a=p.parse_args()
    try:
        if a.action=='schema':o=schema()
        else:
            err(a.request is not None and a.request.stat().st_size<=2*1024*1024,'request is missing or too large')
            r=decode(a.request.read_bytes());api=SDK(a.store)
            if a.action=='batch':o=api.transaction(r)
            elif a.action=='query':o=api.query(r['section'],r['id'],r['box'])
            else:o={'revision':api.rollback(r['expect'])}
        print(data(o).decode())
    except (Fault,ValueError,KeyError,TypeError,AttributeError,OSError) as e:
        f=e.data if isinstance(e,Fault) else {'code':'MOSS_ART_INVALID','message':str(e)}
        print(data({'error':f}).decode());raise SystemExit(2)
