"""Validated non-destructive modifier DAG with incremental evaluation and baking."""
import argparse,io,os,re,subprocess,sys,tempfile,zipfile
from pathlib import Path
from mossrail_document import decode,encode,sha
from mossrail_creative_mesh import topology

ROOT=Path(__file__).resolve().parents[1]
WORKER=ROOT/'tools/creative-studio/blender/modifier_worker.py'
ID=re.compile(r'[a-z][a-z0-9-]{0,40}\Z')
def need(v,m):
    if not v:raise ValueError(m)
def ident(v):return type(v) is str and ID.fullmatch(v)
def shape(x,k):return type(x) is dict and x.keys()==set(k)
def num(v,a,b):return type(v) in (int,float) and a<=v<=b
def ints(v,a,b):return type(v) is int and a<=v<=b
def axis(v):return v in ('X','Y','Z')
def vector(v,a,b):return type(v) is list and len(v)==3 and all(num(x,a,b) for x in v)
def contract(k,p):
    if k=='mirror':ok=shape(p,('axis','merge')) and axis(p['axis']) and type(p['merge']) is bool
    elif k=='array':ok=shape(p,('count','offset')) and ints(p['count'],2,6) and vector(p['offset'],-100,100) and any(p['offset'])
    elif k=='solidify':ok=shape(p,('thickness',)) and num(p['thickness'],.001,10)
    elif k=='bevel':ok=shape(p,('width','segments')) and num(p['width'],.001,4) and ints(p['segments'],1,4)
    elif k=='subdivision':ok=shape(p,('levels',)) and ints(p['levels'],1,2)
    elif k=='lattice':ok=shape(p,('offsets',)) and type(p['offsets']) is list and len(p['offsets'])==8 and all(vector(x,-1,1) for x in p['offsets'])
    elif k in ('bend','twist'):ok=shape(p,('axis','radians')) and axis(p['axis']) and num(p['radians'],-2,2)
    elif k=='shrinkwrap':ok=shape(p,('offset',)) and num(p['offset'],-2,2)
    elif k=='decimate':ok=shape(p,('ratio',)) and num(p['ratio'],.12,1)
    else:ok=False
    need(ok,'Unknown modifier or invalid settings.')
def ordered(graph,sources):
    need(type(graph) is list and 1<=len(graph)<=24,'Invalid modifier graph.')
    nodes={}
    for n in graph:
        need(shape(n,('id','kind','input','enabled','target','params')) and all(ident(n[k]) for k in ('id','input'))
             and n['id'] not in nodes and n['id'] not in sources and type(n['enabled']) is bool
             and (ident(n['target']) if n['kind']=='shrinkwrap' else n['target'] is None),'Invalid graph node contract.')
        contract(n['kind'],n['params']);nodes[n['id']]=n
    pending=list(nodes);ready=set(sources);out=[]
    while pending:
        arrived=[n for n in pending if {nodes[n]['input'],*( [nodes[n]['target']] if nodes[n]['target'] else [])}<=ready]
        need(arrived,'Cycle or missing modifier dependency.')
        for n in arrived:out.append(nodes[n]);ready.add(n);pending.remove(n)
    return out
def clean(t):
    return not any(t[z] for z in ('nonmanifold_edges','orientation_conflicts','disconnected_vertex_fans','degenerate_faces','collapsed_uv_faces'))
def run(d):
    need(shape(d,('sources','stack','edit','apply','output')) and type(d['sources']) is dict and 1<=len(d['sources'])<=6
         and all(ident(k) for k in d['sources']),'Bad modifier document.')
    for raw in d['sources'].values():need(clean(topology(raw)),'Source mesh fails topology/UV checks.')
    seq=ordered(d['stack'],d['sources']);ids={k['id'] for k in seq}
    need(d['output'] in ids and d['apply'] in ids and d['apply']!=d['output']
         and shape(d['edit'],('source','mesh')) and d['edit']['source'] in d['sources'],'Bad edit/bake scope.')
    need(clean(topology(d['edit']['mesh'])),'Edited source fails topology/UV checks.')
    with tempfile.TemporaryDirectory(prefix='moss-modifiers-') as dir_:
        w=Path(dir_);inp=w/'recipe.json';out=w/'reply.json';inp.write_bytes(encode({**d,'ordered':seq}))
        p=subprocess.run(['/usr/bin/prlimit','--as=4294967296','--cpu=25','--core=0','--','/usr/bin/blender',
                          '--background','--factory-startup','--disable-autoexec','--threads','1','--python-exit-code','70',
                          '--python',str(WORKER),'--',str(inp),str(out)],cwd=w,stdin=subprocess.DEVNULL,capture_output=True,
                         timeout=32,env={'PATH':'/usr/bin:/bin','LC_ALL':'C.UTF-8','HOME':'/nonexistent','OMP_NUM_THREADS':'1'})
        need(p.returncode==0 and out.is_file(),(p.stderr+p.stdout).decode(errors='replace')[-700:])
        need(out.stat().st_size<=24*1024*1024,'Modifier evidence exceeds budget.')
        result=decode(out.read_bytes())
    equal=result['incremental']['nodes']==result['full']['nodes'] and result['output_after']==result['output_full']
    same_bake=result['output_after']==result['output_baked']
    need(equal and same_bake,'Evaluation from cache or selective apply altered output.')
    checks={k:{**topology(v),'triangle_equivalent':sum(len(z['verts'])-2 for z in v['faces'])} for k,v in result['step_meshes'].items()}
    need(all(clean(c) for c in checks.values()),'Modifier yielded an invalid mesh.')
    return {'schema':'mossrail.creative-modifiers/v1','stacks':{k:result[k] for k in ('baseline','incremental','full','selective')},
            'stats':checks,'equal_full':equal,'same_selective_apply':same_bake,'baked_id':d['apply'],
            'output_sha256':sha(encode(result['output_after'])),'original_input_sha256':sha(encode(d['sources']))},            {k+'.json':encode(result[k]) for k in ('baked_mesh','output_before','output_after')}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',type=Path,required=True)
    p.add_argument('--zip',action='store_true');a=p.parse_args()
    try:
        with a.job.open('rb') as f:data=f.read(1048577)
        need(len(data)<=1048576,'Modifier job too large.')
        r,fs=run(decode(data))
        if not a.zip:sys.stdout.buffer.write(encode(r));return 0
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
            for k,v in sorted({**fs,'report.json':encode(r)}.items()):z.writestr(k,v)
        sys.stdout.buffer.write(b.getvalue());return 0
    except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError) as e:p.exit(2,encode({'error':str(e)}).decode())
if __name__=='__main__':sys.exit(main())
