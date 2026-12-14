"""MossVector: audited technical paths, GEOS topology and restricted SVG interchange."""
import argparse,ctypes as C,io,json,math,re,sys,zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from svgpathtools import parse_path, Path as CurvePath
from mossrail_document import decode,encode,sha

NS='http://www.w3.org/2000/svg'
ID=re.compile(r'[a-z][a-z0-9-]{0,42}\Z')
D=re.compile(r'[MmLlHhVvCcSsQqTtZz0-9eE, +.\-\t\r\n]{1,8192}\Z')
COL=re.compile(r'#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?\Z')
def need(v,m):
    if not v:raise ValueError(m)
def shape(x,k):return type(x) is dict and x.keys()==set(k)
def ident(x):return type(x) is str and ID.fullmatch(x)
def num(x,a,b):return type(x) in (int,float) and math.isfinite(x) and a<=x<=b
def rgba(x):
    need(type(x) is str and COL.fullmatch(x),'SVG color must be an RGB(A) literal.')
    return tuple(bytes.fromhex(x[1:]+('ff' if len(x)==7 else '')))
def pathdata(d):
    need(type(d) is str and D.fullmatch(d),'Unsupported SVG path command or size.')
    pp=parse_path(d)
    need(1<=len(pp)<=256,'Path segment budget exceeded.')
    for s in pp:
        for p in s.bpoints():need(abs(p)<4096 and math.isfinite(p.real) and math.isfinite(p.imag),'Unbounded Bézier coordinate.')
    return pp
def edit_controls(doc,edits):
    out=decode(encode(doc))
    need(type(edits) is list and 1<=len(edits)<=32,'Bad path edit batch.')
    for e in edits:
        need(shape(e,('path','subpath','segment','control','at')) and ident(e['path'])
             and type(e['subpath']) is int and type(e['segment']) is int and type(e['control']) is int
             and type(e['at']) is list and len(e['at'])==2 and all(num(i,-2048,2048) for i in e['at']),
             'Invalid control-point edit.')
        dr=next((r for r in out['draws'] if r['id']==e['path']),None)
        need(dr is not None,'Path is not editable by ID.')
        paths=pathdata(dr['d']).continuous_subpaths()
        si,j,k=e['subpath'],e['segment'],e['control']
        need(0<=si<len(paths) and 0<=j<len(paths[si]),'Control point outside path.')
        sub=paths[si];segs=list(sub);pts=list(segs[j].bpoints())
        need(0<=k<len(pts),'Control point outside the segment.')
        where=complex(*e['at']);pts[k]=where
        segs[j]=type(segs[j])(*pts)
        # Anchors are shared by adjacent segments; retain closure and linkage.
        neighbor=(j-1 if k==0 else j+1 if k==len(pts)-1 else None)
        if neighbor is not None and (0<=neighbor<len(segs) or sub.isclosed()):
            i=neighbor%len(segs)
            q=list(segs[i].bpoints());q[-1 if k==0 else 0]=where
            segs[i]=type(segs[i])(*q)
        paths[si]=CurvePath(*segs)
        dr['d']=' '.join(p.d() for p in paths)
        pathdata(dr['d'])
    return out
def flatten(d):
    pp=pathdata(d);geo=[];segments=0
    for sub in pp.continuous_subpaths():
        buf=[(sub[0].start.real,sub[0].start.imag)]
        def split(s,a,b,level):
            pa,pb=s.point(a),s.point(b)
            err=max(abs(s.point(a+(b-a)*k)-(pa+(pb-pa)*k)) for k in (.25,.5,.75))
            if err<=.12 or level==10:
                buf.append((pb.real,pb.imag));return
            u=(a+b)*.5;split(s,a,u,level+1);split(s,u,b,level+1)
        for s in sub:
            split(s,0,1,0);segments+=1
            need(len(buf)<=2048,'Flattened path exceeds vertex budget.')
        pts=[buf[0]]
        for p in buf[1:]:
            if math.dist(p,pts[-1])>1e-7:pts.append(p)
        geo.append((pts,sub.isclosed()))
    return geo,segments
def signed(p):
    return sum(a*d-b*c for (a,b),(c,d) in zip(p,p[1:]+p[:1]))*.5
def winding_at(loops,x,y):
    n=0
    for pts in loops:
        for (a,b),(c,d) in zip(pts,pts[1:]+pts[:1]):
            sign=(c-a)*(y-b)-(x-a)*(d-b)
            if b<=y<d and sign>0:n+=1
            elif d<=y<b and sign<0:n-=1
    return n
class Topology:
    def __init__(self):
        self.g=C.CDLL('libgeos_c.so.1'); P=C.c_void_p;I=C.c_int;D=C.c_double;S=C.c_char_p
        self.bind={}
        sig={'GEOS_init_r':(P,[]),'GEOS_finish_r':(None,[P]),'GEOSGeom_destroy_r':(None,[P,P]),
             'GEOSWKTReader_create_r':(P,[P]),'GEOSWKTReader_destroy_r':(None,[P,P]),'GEOSWKTReader_read_r':(P,[P,P,S]),
             'GEOSGeoJSONWriter_create_r':(P,[P]),'GEOSGeoJSONWriter_destroy_r':(None,[P,P]),
             'GEOSGeoJSONWriter_writeGeometry_r':(P,[P,P,P,I]),'GEOSFree_r':(None,[P,P]),
             'GEOSConstrainedDelaunayTriangulation_r':(P,[P,P]),'GEOSisValid_r':(C.c_byte,[P,P]),
             'GEOSisEmpty_r':(C.c_byte,[P,P]),'GEOSArea_r':(I,[P,P,C.POINTER(D)]),
             'GEOSBuffer_r':(P,[P,P,D,I]),'GEOSIntersection_r':(P,[P,P,P]),'GEOSUnion_r':(P,[P,P,P]),
             'GEOSDifference_r':(P,[P,P,P]),'GEOSSymDifference_r':(P,[P,P,P]),
             'GEOSUnaryUnion_r':(P,[P,P]),'GEOSPolygonize_r':(P,[P,C.POINTER(P),C.c_uint])}
        for n,(ret,args) in sig.items():f=getattr(self.g,n);f.restype=ret;f.argtypes=args;self.bind[n]=f
        self.ctx=self.bind['GEOS_init_r']();need(self.ctx,'GEOS failed to initialize.')
        self.reader=self.call('GEOSWKTReader_create_r');self.writer=self.call('GEOSGeoJSONWriter_create_r');self.mem=[]
    def __enter__(self):return self
    def __exit__(self,*_):
        for g in reversed(self.mem):self.call('GEOSGeom_destroy_r',g)
        self.call('GEOSWKTReader_destroy_r',self.reader);self.call('GEOSGeoJSONWriter_destroy_r',self.writer)
        self.bind['GEOS_finish_r'](self.ctx)
    def call(self,k,*args):return self.bind[k](self.ctx,*args)
    def own(self,g):need(g,'GEOS rejected topology.');self.mem.append(g);return g
    def read(self,s):return self.own(self.call('GEOSWKTReader_read_r',self.reader,s.encode()))
    def data(self,g):
        raw=self.call('GEOSGeoJSONWriter_writeGeometry_r',self.writer,g,-1)
        need(raw,'Topology could not serialize.')
        try:return json.loads(C.string_at(raw))
        finally:self.call('GEOSFree_r',raw)
    def area(self,g):
        v=C.c_double();need(self.call('GEOSArea_r',g,C.byref(v)),'Area computation failed.')
        return v.value
    def op(self,k,a,b):return self.own(self.call({'union':'GEOSUnion_r','intersect':'GEOSIntersection_r',
                                         'subtract':'GEOSDifference_r','xor':'GEOSSymDifference_r'}[k],a,b))
    def offset(self,a,dist):return self.own(self.call('GEOSBuffer_r',a,dist,10))
def geom_paths(g):
    t=g['type']; c=g.get('coordinates',[])
    if t=='Polygon':return [c] if c else []
    if t=='MultiPolygon':return c
    if t=='GeometryCollection':return [p for q in g['geometries'] for p in geom_paths(q)]
    return []
def line_wkt(points):
    return ','.join(f'{x:.10f} {y:.10f}' for x,y in points)
def rings_to_geom(geo,loops,mode):
    # Node self-intersections then polygonize primitive faces. Winding decides
    # each face's fill; this correctly handles nested/opposite contours.
    if not loops:return geo.read('POLYGON EMPTY')
    tg=geo.read('MULTILINESTRING('+','.join('('+line_wkt(p if p[0]==p[-1] else p+[p[0]])+')' for p in loops)+')')
    noded=geo.own(geo.call('GEOSUnaryUnion_r',tg))
    arr=(C.c_void_p*1)(noded)
    polys=geom_paths(geo.data(geo.own(geo.call('GEOSPolygonize_r',arr,1))))
    out=geo.read('POLYGON EMPTY')
    for poly in polys:
        g=geo.read('POLYGON('+','.join('('+line_wkt(r)+')' for r in poly)+')')
        need(geo.call('GEOSisValid_r',g)==1,'Polygonized face is invalid.')
        # An interior point from a constrained triangle is robust to holes/concavity.
        tri=geom_paths(geo.data(geo.own(geo.call('GEOSConstrainedDelaunayTriangulation_r',g))))
        if not tri:continue
        q=tri[0][0][:-1];x=sum(a for a,_ in q)/len(q);y=sum(b for _,b in q)/len(q)
        wind=winding_at(loops,x,y)
        if (wind!=0 if mode=='nonzero' else wind%2!=0):out=geo.op('union',out,g)
    return out
def flatten_svg(g):
    return ' '.join('M '+' L '.join(f'{x:.6f} {y:.6f}' for x,y in r[:-1])+' Z'
                    for p in geom_paths(g) for r in p if len(r)>=4)
def style(dr):
    need(shape(dr,('id','d','winding','fill','stroke','stroke_width')) and ident(dr['id'])
         and dr['winding'] in ('nonzero','evenodd') and num(dr['stroke_width'],0,48),'Invalid path style.')
    pathdata(dr['d'])
    fill=dr['fill'];stroke=dr['stroke']
    if fill is not None:
        if type(fill) is str:rgba(fill)
        else:
            need(shape(fill,('from','to','a','b')) and all(type(fill[k]) is list and len(fill[k])==2 and
                     all(num(x,-2048,2048) for x in fill[k]) for k in ('from','to')) and fill['from']!=fill['to'],'Invalid gradient.')
            rgba(fill['a']);rgba(fill['b'])
    if stroke is not None:rgba(stroke)
def svg_export(size,draws,texts):
    w,h=size;root=ET.Element('svg',{'xmlns':NS,'width':str(w),'height':str(h),'viewBox':f'0 0 {w} {h}'})
    defs=ET.SubElement(root,'defs')
    for dr in draws:
        fill=dr['fill']
        if type(fill) is dict:
            gi=dr['id']+'-gradient';a,b=fill['from'],fill['to']
            gr=ET.SubElement(defs,'linearGradient',{'id':gi,'gradientUnits':'userSpaceOnUse','x1':str(a[0]),'y1':str(a[1]),
                    'x2':str(b[0]),'y2':str(b[1])})
            ET.SubElement(gr,'stop',{'offset':'0','stop-color':fill['a']})
            ET.SubElement(gr,'stop',{'offset':'1','stop-color':fill['b']})
            fill='url(#'+gi+')'
        ET.SubElement(root,'path',{'id':dr['id'],'d':dr['d'],'fill-rule':dr['winding'],'fill':fill or 'none',
                  'stroke':dr['stroke'] or 'none','stroke-width':str(dr['stroke_width'])})
    for t in texts:
        el=ET.SubElement(root,'text',{'font-size':str(t['size']),'fill':t['color']})
        ET.SubElement(el,'textPath',{'href':'#'+t['path'],'startOffset':str(t['offset'])}).text=t['text']
    return ET.tostring(root,encoding='utf-8')
def svg_import(raw):
    need(len(raw)<=262144 and b'<!' not in raw and b'<?' not in raw,'Unsupported XML declaration or size.')
    r=ET.fromstring(raw);ns='{'+NS+'}'
    need(r.tag==ns+'svg' and set(r.attrib)=={'width','height','viewBox'},'Unexpected SVG canvas tags.')
    w,h=int(r.attrib['width']),int(r.attrib['height'])
    need(1<=w<=512 and 1<=h<=512 and r.attrib['viewBox']==f'0 0 {w} {h}' and len(r)<=65,'SVG bounds exceeded.')
    gradients={};draws=[];texts=[]
    for c in list(r):
        if c.tag==ns+'defs':
            for g in list(c):
                a=g.attrib
                need(g.tag==ns+'linearGradient' and set(a)=={'id','gradientUnits','x1','x2','y1','y2'} and ident(a['id'])
                     and a['gradientUnits']=='userSpaceOnUse' and len(g)==2,'Unsupported SVG definition.')
                need(all(z.tag==ns+'stop' and set(z.attrib)=={'offset','stop-color'} and len(z)==0 for z in g)
                     and [z.attrib['offset'] for z in g]==['0','1'],'Unsupported gradient stops.')
                gradients[a['id']]={'from':[float(a['x1']),float(a['y1'])],'to':[float(a['x2']),float(a['y2'])],
                                    'a':g[0].attrib['stop-color'],'b':g[1].attrib['stop-color']}
        elif c.tag==ns+'path':
            a=c.attrib;need(set(a)=={'id','d','fill-rule','fill','stroke','stroke-width'} and len(c)==0,'Unsupported SVG path fields.')
            f=a['fill']; match=re.fullmatch(r'url\(#([a-z][a-z0-9-]{0,42})\)',f)
            if match:need(match[1] in gradients,'Unknown local gradient.');f=gradients[match[1]]
            dr={'d':a['d'],'id':a['id'],'winding':a['fill-rule'],'fill':None if f=='none' else f,
                'stroke':None if a['stroke']=='none' else a['stroke'],'stroke_width':float(a['stroke-width'])}
            style(dr);draws.append(dr)
        elif c.tag==ns+'text':
            need(set(c.attrib)=={'font-size','fill'} and len(c)==1 and c[0].tag==ns+'textPath' and
                 set(c[0].attrib)=={'href','startOffset'} and len(c[0])==0,'Unsupported text structure.')
            href=c[0].attrib['href'];need(href.startswith('#') and ident(href[1:]),'Only local SVG text path links supported.')
            texts.append({'path':href[1:],'offset':float(c[0].attrib['startOffset']),'size':int(c.attrib['font-size']),
                          'color':c.attrib['fill'],'text':c[0].text or ''})
        else:raise ValueError('Unsupported SVG node.')
    return {'size':[w,h],'draws':draws,'geometry':[],'text':texts}
def mask(gs,w,h,ss):
    m=Image.new('L',(w*ss,h*ss))
    draw=ImageDraw.Draw(m)
    for poly in geom_paths(gs):
        for i,r in enumerate(poly):draw.polygon([(x*ss,y*ss) for x,y in r],fill=255 if i==0 else 0)
    return m
def composite(image,m,paint,w,h,ss):
    if paint is None:return image
    if type(paint) is str:
        c=rgba(paint);layer=Image.new('RGBA',image.size,c)
        layer.putalpha(m.point([(a*c[3]+127)//255 for a in range(256)]))
    else:
        ox,oy=paint['from'];dx,dy=(b-a for a,b in zip(paint['from'],paint['to']))
        y,x=np.ogrid[:h*ss,:w*ss]
        t=np.clip(((x/ss-ox)*dx+(y/ss-oy)*dy)/(dx*dx+dy*dy),0,1)
        a,b=np.array(rgba(paint['a'])),np.array(rgba(paint['b']))
        q=np.rint(a[None,None,:]+(b-a)[None,None,:]*t[:,:,None]).astype(np.uint8)
        q[:,:,3]=np.rint(q[:,:,3]*np.asarray(m,dtype=float)/255).astype(np.uint8)
        layer=Image.fromarray(q,'RGBA')
    return Image.alpha_composite(image,layer)
def lettering(im,pts,t,ss):
    font=ImageFont.load_default(size=t['size']*ss)
    d=t['offset'];total=0;metrics=[]
    for p,q in zip(pts,pts[1:]):
        dist=math.dist(p,q)
        if dist>0:metrics.append((total,total+dist,p,q))
        total+=dist
    count=0
    for c in t['text']:
        adv=font.getlength(c)/ss
        if d+adv/2>total:break
        k=d+adv/2
        a,b,p,q=next(seg for seg in metrics if seg[0]<=k<=seg[1])
        x,y=(p[i]+(q[i]-p[i])*(k-a)/(b-a) for i in (0,1))
        left,top,right,bottom=font.getbbox(c)
        mark=Image.new('RGBA',(max(right-left+4,1),max(bottom-top+4,1)))
        ImageDraw.Draw(mark).text((2-left,2-top),c,font=font,fill=rgba(t['color']))
        turn=-math.degrees(math.atan2(q[1]-p[1],q[0]-p[0]))
        mark=mark.rotate(turn,expand=True,resample=Image.Resampling.BICUBIC)
        im.alpha_composite(mark,(round(x*ss-mark.width/2),round(y*ss-mark.height/2)))
        d+=adv;count+=1
    return count
def run(d):
    need(shape(d,('size','draws','geometry','text')) and type(d['size']) is list and len(d['size'])==2 and
         all(type(x) is int and 1<=x<=512 for x in d['size']) and type(d['draws']) is list and 1<=len(d['draws'])<=32
         and type(d['geometry']) is list and len(d['geometry'])<=12 and type(d['text']) is list and len(d['text'])<=8,'Bad vector document.')
    w,h=d['size'];ss=4;im=Image.new('RGBA',(w*ss,h*ss));rendered=[];cached={};geo_rows={}
    with Topology() as g:
        def draw(dr,provided=None):
            style(dr);k=dr['id'];need(k not in cached,'Repeated path ID.')
            f,n=flatten(dr['d']); raw=[pts for pts,end in f if end and len(pts)>=4]
            fill=provided if provided is not None else rings_to_geom(g,raw,dr['winding'])
            cached[k]=(fill,f);stats={'input_segments':n,'loops_winding':[signed(p) for p in raw],'fill_area':g.area(fill)}
            triangles=geom_paths(g.data(g.own(g.call('GEOSConstrainedDelaunayTriangulation_r',fill)))) if raw else []
            tr_area=sum(abs(signed([tuple(q) for q in p[0][:-1]])) for p in triangles)
            need(abs(tr_area-stats['fill_area'])<1e-5,'Tessellation area does not match fill.')
            stats.update(triangles=len(triangles),triangle_area=tr_area)
            geo_rows[k]=stats
            nonlocal im
            if dr['fill'] is not None:im=composite(im,mask(g.data(fill),w,h,ss),dr['fill'],w,h,ss)
            if dr['stroke'] and dr['stroke_width']>0:
                lines=g.read('MULTILINESTRING('+','.join('('+line_wkt(p)+')' for p,_ in f if len(p)>=2)+')')
                im=composite(im,mask(g.data(g.offset(lines,dr['stroke_width']/2)),w,h,ss),dr['stroke'],w,h,ss)
            rendered.append(dr)
        for row in d['draws']:draw(row)
        for row in d['geometry']:
            need(shape(row,('id','kind','a','b','distance','color')) and ident(row['id']) and row['a'] in cached and
                 row['kind'] in ('union','intersect','subtract','xor','offset'),'Unknown geometry operation.')
            a=cached[row['a']][0]
            if row['kind']=='offset':
                need(row['b'] is None and num(row['distance'],-24,24),'Offset radius out of range.')
                geom=g.offset(a,row['distance'])
            else:
                need(row['b'] in cached and row['distance'] is None,'Bad Boolean inputs.')
                geom=g.op(row['kind'],a,cached[row['b']][0])
            dstr=flatten_svg(g.data(geom))
            need(dstr,'An empty boolean result has no drawable path.')
            draw({'id':row['id'],'d':dstr,'fill':row['color'],'winding':'evenodd','stroke':None,'stroke_width':0},geom)
        counts={}
        for t in d['text']:
            need(shape(t,('path','text','size','color','offset')) and t['path'] in cached and type(t['text']) is str and
                 1<=len(t['text'])<=64 and t['text'].isprintable() and type(t['size']) is int and
                 4<=t['size']<=36 and num(t['offset'],0,2000),'Invalid text on path.')
            pts=cached[t['path']][1][0][0];counts[t['path']]=lettering(im,pts,t,ss)
    out=io.BytesIO();pic=im.resize((w,h),Image.Resampling.LANCZOS);pic.save(out,format='PNG')
    svg=svg_export(d['size'],rendered,d['text'])
    return {'schema':'mossrail.mossvector/v1','size':d['size'],'paths':geo_rows,'text_glyphs':counts,'antialias_supersample':ss,
            'svg_sha256':sha(svg),'preview_sha256':sha(out.getvalue()),'aa_pixels':sum(0<v<255 for v in pic.getchannel('A').getdata())},svg,out.getvalue()
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input',type=Path,required=True)
    p.add_argument('--edit',type=Path);p.add_argument('--svg-input',action='store_true');p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with a.input.open('rb') as f:b=f.read(262145)
        need(len(b)<=262144,'Input budget exceeded.')
        d=svg_import(b) if a.svg_input else decode(b)
        if a.edit:
            with a.edit.open('rb') as f:script=f.read(65537)
            need(len(script)<=65536,'Edit batch exceeds byte budget.');d=edit_controls(d,decode(script))
        r,s,i=run(d)
        if not a.zip:sys.stdout.buffer.write(encode(r));return 0
        out=io.BytesIO()
        with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
            for n,v in [('vector.svg',s),('preview.png',i),('receipt.json',encode(r))]:z.writestr(n,v)
        sys.stdout.buffer.write(out.getvalue());return 0
    except (ValueError,TypeError,KeyError,IndexError,OSError,ET.ParseError) as e:p.exit(2,encode({'error':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
