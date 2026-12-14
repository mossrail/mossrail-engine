"""Authored humanoid modules projected to an indexed skinning input."""
import re

ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z')
FACES = ((0,2,1),(0,3,2),(4,5,6),(4,6,7),(0,1,5),(0,5,4),
         (1,2,6),(1,6,5),(2,3,7),(2,7,6),(3,0,4),(3,4,7))


def _need(ok,msg):
    if not ok:
        raise ValueError(msg)


def _id(x):
    return type(x) is str and len(x)<=64 and ID.fullmatch(x) is not None


def _num(x,a,b):
    return type(x) in (int,float) and a<=x<=b


def _point(x):
    return type(x) is list and len(x)==3 and all(_num(v,-10000,10000) for v in x)


def _boxes(rows):
    _need(type(rows) is list and 1<=len(rows)<=16,'Expected one to sixteen boxes per module LOD.')
    for row in rows:
        _need(type(row) is dict and row.keys()=={'min','max'} and _point(row['min']) and _point(row['max'])
              and all(a<b for a,b in zip(row['min'],row['max'])),'Invalid nonempty authored box.')
    low=[min(q['min'][axis] for q in rows) for axis in range(3)]
    high=[max(q['max'][axis] for q in rows) for axis in range(3)]
    return low, high


def _vertices(lo,hi):
    a,b,c=lo; x,y,z=hi
    return [[a,b,c],[x,b,c],[x,y,c],[a,y,c],[a,b,z],[x,b,z],[x,y,z],[a,y,z]]


def build(spec):
    """Build near or low geometry with detached weights and stable per-part indices."""
    _need(type(spec) is dict and spec.keys()=={'joints','parts','lod'} and spec['lod'] in ('near','low'),
          'Expected an explicit rig part map and selected LOD.')
    joints,parts,lod=(spec[k] for k in ('joints','parts','lod'))
    _need(type(joints) is list and 1<=len(joints)<=64 and type(parts) is list and 1<=len(parts)<=64,
          'Joint or part count outside budget.')
    by_joint={}; hinge_rows=[]
    for row in joints:
        _need(type(row) is dict and row.keys()=={'id','parent','at','limits'}, 'Invalid authored joint fields.')
        key,parent,at,lim=(row[k] for k in ('id','parent','at','limits'))
        _need(_id(key) and key not in by_joint and (parent is None or _id(parent)) and _point(at)
              and type(lim) is list and len(lim)==2 and _num(lim[0],-180,0) and _num(lim[1],0,180),
              'Invalid joint identifier, position, or signed rotation limits.')
        by_joint[key]=parent
        hinge_rows.append({'id':key,'parent':parent,'at':list(at),'limits':list(lim)})
    _need(sum(v is None for v in by_joint.values())==1,'A rig needs exactly one root.')
    for key in by_joint:
        path=set(); parent=key
        while parent is not None:
            _need(parent in by_joint and parent not in path,'Unknown joint parent or joint cycle.')
            path.add(parent); parent=by_joint[parent]
    for row in hinge_rows:
        if row['parent'] is not None:
            p=next(j for j in hinge_rows if j['id']==row['parent'])
            _need(p['at']!=row['at'],'Parent/child joint positions must form a nonzero bone.')
    vertices=[]; triangles=[]; report={}; counts={'near':0,'low':0}
    for row in parts:
        required={'id','layer','joint','blend','near','low'}
        _need(type(row) is dict and required<=row.keys()<=required|{'tags'},'Invalid module fields.')
        key,layer,joint,blend=(row[k] for k in ('id','layer','joint','blend'))
        tags=row.get('tags',[])
        _need(_id(key) and key not in report and _id(layer) and _id(joint) and joint in by_joint
              and type(tags) is list and len(tags)<=16 and all(map(_id,tags)) and len(set(tags))==len(tags),
              'Invalid module ID, layer, tags or joint.')
        if blend is not None:
            _need(type(blend) is dict and blend.keys()=={'joint','axis','from','to'},'Invalid two-joint blend.')
            other,axis,f,t=(blend[k] for k in ('joint','axis','from','to'))
            _need(_id(other) and other in by_joint and other!=joint
                  and (by_joint[other]==joint or by_joint[joint]==other) and axis in ('x','y','z')
                  and _num(f,-10000,10000) and _num(t,-10000,10000) and abs(t-f)>=1e-6,
                  'Blend joints must be linked and have a nonzero coordinate ramp.')
            component='xyz'.index(axis)
        near,low=(_boxes(row[k]) for k in ('near','low'))
        _need(len(row['low'])<=len(row['near']) and all(a<=b<=c<=d for a,b,c,d in zip(near[0],low[0],low[1],near[1])),
              'Low module must stay inside the near AABB without adding boxes.')
        for level in counts:
            counts[level]+=len(row[level])
        _need(counts['near']<=256,'Module geometry budget exceeded.')
        first=len(triangles)
        for box in row[lod]:
            offset=len(vertices)
            for p in _vertices(box['min'],box['max']):
                weight=0 if blend is None else min(1.,max(0.,(p[component]-f)/(t-f)))
                pair=[[joint,1-weight]] if weight<1 else []
                if weight: pair.append([other,weight])
                vertices.append({'position':p,'weights':pair})
            triangles.extend([[offset+a,offset+b,offset+c] for a,b,c in FACES])
        report[key]={'layer':layer,'tags':list(tags),'triangle_indices':list(range(first,len(triangles))),
                     'near_aabb':{'min':near[0],'max':near[1]},'low_aabb':{'min':low[0],'max':low[1]}}
    return {'vertices':vertices,'triangles':triangles,'parts':report,'joints':hinge_rows,
            'audit':{'schema':'mossrail.studio-rig-character/v1','lod':lod,'boxes':counts,
                     'low_inside_near_aabb':True,'weights':'linear-adjacent-joint-ramp',
                     'joint_limits':'validated-authored-not-solved'}}
