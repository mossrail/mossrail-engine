"""Hierarchical 2D/2.5D proxy textures for repeated static sprite clusters."""
from hashlib import sha256
from mossrail_document import fail
from mossrail_render2d import frame
from mossrail_render2d_atlas import atlas,name

def need(ok,msg):
    if not ok:fail('MR_OPTIMIZE_HLOD',msg)

def bounded(v,lo,hi):
    return type(v) is int and lo<=v<=hi

def point(v,lo,hi):
    return type(v) is list and len(v)==2 and all(bounded(x,lo,hi) for x in v)

def run(root,s):
    need(type(s) is dict and s.keys()=={'sprites','viewport','group_size','members','instances','near_radius','camera'},'Invalid HLOD plan.')
    sprites,size,extent,members,instances,radius,camera=(s[k] for k in ('sprites','viewport','group_size','members','instances','near_radius','camera'))
    need(type(sprites) is dict and 1<=len(sprites)<=12 and all(map(name,sprites)) and 'proxy' not in sprites
         and point(size,1,1024) and point(extent,1,512) and point(camera,-4096,4096)
         and type(members) is list and 2<=len(members)<=32 and type(instances) is list and 2<=len(instances)<=128
         and all(point(x,-8192,8192) for x in instances) and bounded(radius,0,8192),'Invalid bounded cluster.')
    images,_=atlas({'sprites':sprites},root)
    for row in members:
        need(type(row) is dict and row.keys()=={'sprite','at'} and name(row['sprite']) and row['sprite'] in images
             and point(row['at'],0,512),'Invalid cluster member.')
        im=images[row['sprite']]
        need(row['at'][0]+im.width<=extent[0] and row['at'][1]+im.height<=extent[1],'Proxy would clip a member.')
        hist=im.getchannel('A').histogram()
        need(hist[0]+hist[255]==im.width*im.height,'Exact proxy groups require cutout alpha.')
    def command(row,xy):
        return {'sprite':row['sprite'],'at':[row['at'][i]+xy[i] for i in (0,1)]}
    full=[];low=[];near=far=0
    for xy in instances:
        cluster=[command(m,xy) for m in members]
        full.extend(cluster)
        if max(abs(xy[i]-camera[i]) for i in (0,1))<=radius:
            low.extend(cluster)
            near+=1
        else:
            low.append({'sprite':'proxy','at':xy})
            far+=1
    need(far>0 and near>0,'Include both near and far groups to exercise HLOD.')
    base={'schema':'mossrail.render2d/v1','sprites':sprites,'present':'present'}
    stage={'id':'present','size':size,'camera':{'x':camera[0],'y':camera[1]},'clear':[7,9,14,255]}
    ref,ref_r=frame({**base,'passes':[{**stage,'commands':full}]},root,0)
    opt,opt_r=frame({**base,'passes':[{'id':'proxy','size':extent,'commands':members},{**stage,'commands':low}]},root,0)
    raw=ref.tobytes()
    need(raw==opt.tobytes(),'Repeated cluster proxy changed output or compositing order.')
    return {'schema':'mossrail.optimize-hlod/v1','pixels_equal':True,'rgba_sha256':sha256(raw).hexdigest(),
            'near_clusters':near,'far_clusters':far,
            'base_commands':ref_r['commands'],'optimized_commands_with_proxy':opt_r['commands'],
            'base_raster_work':ref_r['raster_work'],'optimized_raster_work':opt_r['raster_work'],
            'scope':'2D static cutout-cluster proxy; no generated art or geometry simplification'}
