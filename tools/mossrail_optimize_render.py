"""Verified scene-local spatial pruning, object reuse and GLES sprite instancing."""
from hashlib import sha256
from time import perf_counter_ns
from mossrail_document import fail
from mossrail_render2d import frame
from mossrail_render2d_atlas import atlas,name

def need(ok,msg):
    if not ok:fail('MR_OPTIMIZE_RENDER',msg)

def integer(v,a,b):
    return type(v) is int and a<=v<=b

def point(v,cap):
    return type(v) is list and len(v)==2 and all(integer(x,-cap,cap) for x in v)

def view_rect(camera, w, h):
    """Exact world-space query for integer, zoom-1 unrounded position draws."""
    return camera[0],camera[1],camera[0]+w,camera[1]+h

def overlaps(a,b):
    return a[0]<b[2] and a[2]>b[0] and a[1]<b[3] and a[3]>b[1]

class Pool:
    """A bounded pool of mutable command records; no image or scene state shared."""
    def __init__(self,capacity):
        self.records=[{} for _ in range(capacity)]
        self.used=self.high=self.produced=0
    def reset(self):
        self.used=0
    def take(self,item):
        need(self.used<len(self.records),'Sprite pool capacity exceeded.')
        cmd=self.records[self.used]
        self.used+=1
        self.produced+=1
        self.high=max(self.high,self.used)
        cmd.clear()
        cmd.update(item)
        return cmd

def tree(indexed, leaf=12):
    xs=[row[2][0] for row in indexed]
    ys=[row[2][1] for row in indexed]
    bounds=(min(xs),min(ys),max(row[2][2] for row in indexed),max(row[2][3] for row in indexed))
    if len(indexed)<=leaf:
        return bounds,indexed,None
    axis=int(bounds[3]-bounds[1]>bounds[2]-bounds[0])
    ordered=sorted(indexed,key=lambda row:(row[2][axis]+row[2][axis+2],row[0]))
    split=len(ordered)//2
    return bounds,[],(tree(ordered[:split],leaf),tree(ordered[split:],leaf))

def visible(node,view,counters,output):
    bounds,leaf,children=node
    counters['groups_checked']+=1
    if not overlaps(bounds,view):
        counters['groups_culled']+=1
        return
    if children:
        for child in children:visible(child,view,counters,output)
    else:
        for index,item,rect in leaf:
            counters['instances_checked']+=1
            if overlaps(rect,view):output.append((index,item))

def run(root,spec):
    need(type(spec) is dict and spec.keys()=={'sprites','grid','viewport','cameras','gles'},'Invalid optimization render plan.')
    sprites,grid,size,cameras,gles=(spec[k] for k in ('sprites','grid','viewport','cameras','gles'))
    need(type(sprites) is dict and 1<=len(sprites)<=12 and all(map(name,sprites))
         and type(grid) is dict and grid.keys()=={'columns','rows','step','origin'}
         and integer(grid['columns'],1,64) and integer(grid['rows'],1,64)
         and grid['columns']*grid['rows']<=1400 and integer(grid['step'],1,384)
         and point(grid['origin'],2048) and point(size,1280) and all(x>=1 for x in size)
         and size[0]*size[1]<=1024*512 and type(cameras) is list and 2<=len(cameras)<=12
         and all(point(x,16000) for x in cameras) and type(gles) is bool,'Invalid bounded render fixture.')
    tex,_=atlas({'sprites':sprites},root)
    ids=sorted(sprites)
    origin=grid['origin']
    template=[]
    for row in range(grid['rows']):
        for col in range(grid['columns']):
            ix=row*grid['columns']+col
            x,y=origin[0]+col*grid['step'],origin[1]+row*grid['step']
            sid=ids[(row+col)%len(ids)]
            im=tex[sid]
            template.append((ix,{'sprite':sid,'at':[x,y],'layer':(ix%3)-1,
                                 'sort_y':y+im.height},
                             (x,y,x+im.width,y+im.height)))
    # pool capacity only reserves records for one real maximal in-view result.
    index=tree(template)
    sweeps=[]
    work={'groups_checked':0,'groups_culled':0,'instances_checked':0}
    for camera in cameras:
        found=[]
        visible(index,view_rect(camera,*size),work,found)
        sweeps.append(sorted(found,key=lambda pair:pair[0]))
    need(any(sweeps),'No visible sprites in requested views.')
    pool=Pool(max(map(len,sweeps)))
    support={'schema':'mossrail.render2d/v1','sprites':sprites,'present':'view'}
    baseline_slots,baseline_draws,gpu_calls=0,0,0
    summaries=[]
    for cam,items in zip(cameras,sweeps):
        pass_def={'id':'view','size':size,'camera':{'x':cam[0],'y':cam[1]},'y_sort':True,
                  'clear':[14,18,23,255]}
        full={**support,'passes':[{**pass_def,'commands':[dict(cmd) for _,cmd,_ in template]}]}
        baseline_slots+=len(template)
        t0=perf_counter_ns()
        baseline,br=frame(full,root,0)
        t1=perf_counter_ns()
        pool.reset()
        fast={**support,'passes':[{**pass_def,'backend':'gles-batch' if gles else 'cpu',
                                  'commands':[pool.take(cmd) for _,cmd in items]}]}
        optimized,orr=frame(fast,root,0)
        t2=perf_counter_ns()
        pixel_bytes=baseline.tobytes()
        need(pixel_bytes==optimized.tobytes(),'Optimized output differs from CPU baseline.')
        baseline_draws+=br['passes']['view']['drawn']
        if gles:
            gpu_calls+=orr['passes']['view']['gpu']['draw_calls']
        summaries.append({'camera':cam,'bytes_equal':True,'rgba_sha256':sha256(pixel_bytes).hexdigest(),
                          'base_commands':br['commands'],'optimized_commands':orr['commands'],
                          'baseline_elapsed_ns':t1-t0,'optimized_elapsed_ns':t2-t1})
    return {'schema':'mossrail.optimize-render/v1','pixels_equal':True,
            'render_backend':'gles-batch' if gles else 'cpu',
            'baseline':{'command_records_created':baseline_slots,'per_instance_raster_calls':baseline_draws},
            'optimized':{'command_records_reserved':len(pool.records),'command_submissions':pool.produced,
                         'pool_peak':pool.high,'gles_draw_calls':gpu_calls if gles else None,**work},
            'frames':summaries}
