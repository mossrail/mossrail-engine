"""Local deformation of existing authored facial mesh parts."""
import math

MOUTH='mouth'
EYES=('eye-l','eye-r')
BROWS=('brow-l','brow-r')


def _need(ok,message):
    if not ok:
        raise ValueError(message)


def _num(x,lo,hi):
    return type(x) in (int,float) and lo<=x<=hi


def _bbox(positions,indices):
    return [(min(positions[i][axis] for i in indices),max(positions[i][axis] for i in indices)) for axis in range(3)]


def _size(box,axis):
    return box[axis][1]-box[axis][0]


def deform(rig,pose):
    """Preserve mesh topology and skin influences; apply face geometry before skinning."""
    _need(type(rig) is dict and {'vertices','triangles','parts'}<=rig.keys()
          and type(pose) is dict and pose.keys()=={'visemes','blink','gaze','brow'},
          'Expected authored rig geometry and explicit face pose.')
    vertices,triangles,parts=(rig[k] for k in ('vertices','triangles','parts'))
    _need(type(vertices) is list and 1<=len(vertices)<=8192 and type(triangles) is list and
          1<=len(triangles)<=16384 and type(parts) is dict and len(parts)<=64 and
          {MOUTH,*EYES,'head'}<=parts.keys(),'Missing or excessive facial rig data.')
    vis,blink,gaze,brow=(pose[k] for k in ('visemes','blink','gaze','brow'))
    _need(type(vis) is dict and vis.keys()=={'open','wide','round','closed'}
          and all(_num(v,0,1) for v in vis.values()) and sum(vis.values())<=1+1e-9,
          'Viseme weights must each be in [0,1] and sum to at most one.')
    _need(type(gaze) in (list,tuple) and len(gaze)==2 and all(_num(x,-1,1) for x in gaze) and
          type(blink) is dict and blink.keys()=={'left','right'} and all(_num(v,0,1) for v in blink.values())
          and type(brow) is dict and brow.keys()=={'left','right'} and all(_num(v,-1,1) for v in brow.values()),
          'Invalid gaze, independent blink weights or brow displacement.')
    before=[]; out=[]
    for row in vertices:
        _need(type(row) is dict and row.keys()=={'position','weights'} and type(row['position']) is list
              and len(row['position'])==3 and all(_num(x,-10000,10000) for x in row['position'])
              and type(row['weights']) is list and 1<=len(row['weights'])<=8
              and all(type(pair) is list and len(pair)==2 and type(pair[0]) is str
                      and 1<=len(pair[0])<=64 and _num(pair[1],0,1) for pair in row['weights'])
              and abs(math.fsum(p[1] for p in row['weights'])-1)<=1e-8,
              'Invalid authored skin vertex.')
        before.append(row['position'])
        out.append({'position':list(row['position']),'weights':[list(pair) for pair in row['weights']]})
    _need(all(type(tri) is list and len(tri)==3 and all(type(i) is int and 0<=i<len(vertices)
              for i in tri) for tri in triangles),'Invalid facial triangle indices.')
    face={}; owner={}
    for name,row in parts.items():
        _need(type(row) is dict and type(row.get('triangle_indices')) is list and 1<=len(row['triangle_indices'])<=len(triangles)
              and all(type(i) is int and 0<=i<len(triangles) for i in row['triangle_indices'])
              and len(row['triangle_indices'])==len(set(row['triangle_indices'])),'Invalid part triangle ownership.')
        inds={v for i in row['triangle_indices'] for v in triangles[i]}
        if name in (MOUTH,*EYES,*BROWS,'head'):
            face[name]=sorted(inds)
        for i in inds:
            if i in owner and (name in (MOUTH,*EYES,*BROWS) or owner[i] in (MOUTH,*EYES,*BROWS)):
                raise ValueError('Deformed parts must not share vertices with other modules.')
            owner[i]=name
    head=_bbox(before,face['head'])
    hw,hh=_size(head,0),_size(head,1)
    _need(hw>0 and hh>0,'Head must have finite nonzero extent.')
    moved=0; part_metrics={}
    for name,indices in face.items():
        if name=='head':
            continue
        ext=_bbox(before,indices)
        _need(_size(ext,0)>0 and _size(ext,1)>0,'Facial module width and height must be nonzero.')
        cx,cy=((lo+hi)*.5 for lo,hi in ext[:2])
        tx=ty=0.; sx=sy=1.
        if name==MOUTH:
            sx=1+.70*vis['wide']-.45*vis['round']-.10*vis['closed']
            sy=1+1.2*vis['open']+.55*vis['round']-.25*vis['wide']-.88*vis['closed']
        elif name in EYES:
            side='left' if name=='eye-l' else 'right'
            sy=1-.94*blink[side]
            tx=gaze[0]*hw*.035; ty=gaze[1]*hh*.03
        else:
            side='left' if name=='brow-l' else 'right'
            ty=brow[side]*hh*.04
        for i in indices:
            p=out[i]['position']
            p[0]=cx+(p[0]-cx)*sx+tx if sx!=1 or tx else p[0]
            p[1]=cy+(p[1]-cy)*sy+ty if sy!=1 or ty else p[1]
            moved+=p!=before[i]
        positions=[row['position'] for row in out]
        ext2=_bbox(positions,indices)
        part_metrics[name]={'width_before':_size(ext,0),'height_before':_size(ext,1),
                            'width_after':_size(ext2,0),'height_after':_size(ext2,1),
                            'max_displacement':max(math.dist(before[i],positions[i]) for i in indices)}
    return {'vertices':out,'triangles':[list(tri) for tri in triangles],
            'receipt':{'schema':'mossrail.studio-face-geometry/v1','parts':part_metrics,
                       'changed_vertices':moved,'lip_gape':part_metrics[MOUTH]['height_after'],
                       'eye_height':{'left':part_metrics['eye-l']['height_after'],
                                     'right':part_metrics['eye-r']['height_after']},
                       'eye_aim':'local-blockout-translation-not-optical-rotation'}}
