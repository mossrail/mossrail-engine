"""Deterministic diagnostic 3D lighting and bake for authored probes."""
from hashlib import sha256
import math

from mossrail_document import decode,fail
from mossrail_light_geometry import unit,dot
from mossrail_access_policy import identifier

SCHEMA='mossrail.lighting/v1'
FIELDS={'schema','tick','camera','ambient','fog','exposure','samples','lights','boxes','ray_budget'}
SAMPLE={'id','pos','normal','albedo','roughness','emissive'}
LIGHT={'id','kind','pos','dir','color','power','range','inner','outer','size','velocity'}
BOX={'id','lo','hi','albedo','emissive'}

def need(ok,msg,code='MR_LIGHTING_SCHEMA'):
    if not ok: fail(code,msg)
def num(x,a,b):
    return type(x) in (int,float) and a<=x<=b
def integer(x,a,b):
    return type(x) is int and a<=x<=b
def vect(x,a,b):
    return type(x) is list and len(x)==3 and all(num(v,a,b) for v in x)
def positional(v):
    return vect(v,-10000,10000)
def normalized(v):
    return vect(v,-1,1) and dot(v,v)>1e-12
def shape(x,keys):
    return type(x) is dict and x.keys()==keys
def valid(doc):
    need(shape(doc,FIELDS) and doc['schema']==SCHEMA and integer(doc['tick'],0,600)
         and integer(doc['ray_budget'],1,100_000),'Expected bounded lighting scene v1.')
    cam,amb,fog,exp=(doc[k] for k in ('camera','ambient','fog','exposure'))
    need(shape(cam,{'pos'}) and positional(cam['pos']), 'Invalid camera position.')
    need(type(amb) is dict and {'sky','ground','strength','hour'}<=amb.keys()<={'sky','ground','strength','hour','panorama'} and all(vect(amb[k],0,32) for k in ('sky','ground'))
         and num(amb['strength'],0,16) and num(amb['hour'],0,24),'Invalid ambient or sky settings.')
    if 'panorama' in amb:
        pan=amb['panorama']
        need(shape(pan,{'width','height','rgb'}) and integer(pan['width'],2,64) and integer(pan['height'],2,32)
             and type(pan['rgb']) is list and len(pan['rgb'])==pan['width']*pan['height']
             and all(vect(row,0,32) for row in pan['rgb']),'Invalid bounded panorama radiance grid.')
    need(shape(fog,{'density','color','steps'}) and num(fog['density'],0,4) and vect(fog['color'],0,16)
         and integer(fog['steps'],1,32),'Invalid fog settings.')
    need(shape(exp,{'mode','value','target'}) and exp['mode'] in ('manual','auto') and num(exp['value'],.001,100)
         and num(exp['target'],.005,5),'Invalid exposure settings.')
    for key,limit,min_ in [('samples',256,1),('boxes',64,0),('lights',16,0)]:
        items=doc[key]
        need(type(items) is list and min_<=len(items)<=limit,'Lighting scene exceeds sample/object count.')
        seen=set()
        for row in items:
            fields={'samples':SAMPLE,'boxes':BOX,'lights':LIGHT}[key]
            need(shape(row,fields) and identifier(row['id']) and row['id'] not in seen,'Unknown or duplicate lighting record.')
            seen.add(row['id'])
            if key=='samples':
                need(positional(row['pos']) and normalized(row['normal']) and vect(row['albedo'],0,1)
                     and vect(row['emissive'],0,32) and num(row['roughness'],0,1),'Invalid receiver attributes.')
            elif key=='boxes':
                need(positional(row['lo']) and positional(row['hi']) and all(x<y for x,y in zip(row['lo'],row['hi']))
                     and vect(row['albedo'],0,1) and vect(row['emissive'],0,32),'Invalid bounded ray object.')
            else:
                need(row['kind'] in ('point','spot','area','directional') and positional(row['pos'])
                     and normalized(row['dir']) and vect(row['color'],0,16) and num(row['power'],0,256)
                     and num(row['range'],.01,1000) and num(row['inner'],-1,1) and num(row['outer'],-1,row['inner'])
                     and num(row['size'],0,32) and vect(row['velocity'],-16,16),'Invalid bounded direct light.')
    return doc

def run(workspace,scene,format):
    from mossrail_light_direct import direct
    from mossrail_light_indirect import indirect
    from mossrail_light_display import fog,tone
    from mossrail_light_atlas import cascade,depth_grid,screen_reflection
    raw,_=workspace.read(scene,256*1024)
    doc=valid(decode(raw))
    camera,ambient,boxes=doc['camera'],doc['ambient'],doc['boxes']
    light=next((l for l in sorted(doc['lights'],key=lambda l:l['id']) if l['kind']=='directional'),None)
    reserved=64+(128 if light is not None else 0)+len(doc['samples'])*(
        8+sum(9 if lamp['kind']=='area' else 1 for lamp in doc['lights']))
    need(reserved<=doc['ray_budget'],'Worst-case lighting rays exceed the declared budget.','MR_LIGHTING_BUDGET')
    shadow_depth,work=cascade(light,camera,boxes)
    screen,depth_rays=depth_grid(camera,boxes)
    work+=depth_rays
    need(work<=doc['ray_budget'],'Depth captures exceed the ray budget.','MR_LIGHTING_BUDGET')
    samples=[];colors=[]
    for sample in doc['samples']:
        d=direct(sample,doc['lights'],boxes,doc['tick'])
        ambient_terms=indirect(sample,boxes,ambient,camera)
        reflection=screen_reflection(sample,camera,screen)
        work+=d['shadow_rays']+ambient_terms['rays']
        need(work<=doc['ray_budget'],'Lighting pass exceeds the ray budget.','MR_LIGHTING_BUDGET')
        rough=sample['roughness']
        total=[d['rgb'][k]+ambient_terms['rgb'][k]*sample['albedo'][k]+
           (ambient_terms['reflection'][k] if reflection is None else reflection['rgb'][k])*(1-rough)*.2+
           sample['emissive'][k] for k in range(3)]
        volume=fog(total,sample,camera,doc['fog'],[1,1,1])
        colors.append(volume['rgb'])
        samples.append({'id':sample['id'],'pos':sample['pos'],'direct':d,'indirect':ambient_terms,
                        'screen_reflection':reflection,'volume':volume,'unfogged_rgb':total,'linear_rgb':volume['rgb']})
    result=tone(colors,doc['exposure'])
    for s,pixel in zip(samples,result['pixels']):
        s['pixel']=pixel
    lightmap={'schema':'mossrail.lightmap/v1','source_sha256':sha256(raw).hexdigest(),
              'exposure':result['exposure'],'receivers':[{k:s[k] for k in ('id','pos','linear_rgb','pixel')} for s in samples]}
    if format=='lightmap':
        return lightmap
    return {'schema':'mossrail.lighting-report/v1','samples':samples,'exposure':result['exposure'],
            'mean_luminance':result['mean_luminance'],'rays_used':work,'rays_reserved':reserved,'lightmap':lightmap,
            'directional_shadow_atlas':shadow_depth,
            'screen_depth':{'size':[8,8],'height_samples':screen['heights']},'backend':'cpu-ray-lighting',
            'ambient_source':'panorama' if 'panorama' in ambient else 'analytic-sky'}
