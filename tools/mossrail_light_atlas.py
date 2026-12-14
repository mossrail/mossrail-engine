"""Diagnostic directional cascades and depth-based screen-plane reflection."""
from mossrail_light_geometry import add,cast,cross,dot,mul,sub,unit,reflect

def cascade(light,camera,boxes):
    if light is None:
        return [],0
    direction=unit(light['dir'])
    tangent=unit(cross(direction,[0,1,0] if abs(direction[1])<.95 else [1,0,0]))
    bitangent=unit(cross(direction,tangent))
    # Nested depth tiles around the camera. Different measured texel footprints.
    origin=sub(camera['pos'],mul(direction,128))
    out=[]
    for span,res in ((8,8),(32,8)):
        depths=[]
        for y in range(res):
            row=[]
            for x in range(res):
                right=((x+.5)/res*2-1)*span
                up=((y+.5)/res*2-1)*span
                p=add(add(origin,mul(tangent,right)),mul(bitangent,up))
                hit=cast(p,direction,256,boxes)
                row.append(None if hit is None else hit['t'])
            depths.append(row)
        out.append({'span':span,'resolution':[res,res],'depth':depths,'world_texel':2*span/res,
                    'direction':direction,'origin':origin,'right':tangent,'up':bitangent})
    return out,128

def depth_grid(camera,boxes):
    """Capture a top-down 8×8 visible-depth diagnostic for screen-space rays."""
    span=16
    res=8
    p=camera['pos']
    z=[];colors=[]
    for row in range(res):
        height=[];pixel=[]
        for col in range(res):
            x=p[0]+(col+.5)*4-span
            nz=p[2]+(row+.5)*4-span
            hit=cast([x,p[1]+128,nz],[0,-1,0],256,boxes)
            height.append(hit['pos'][1] if hit else None)
            pixel.append({'id':hit['id'],'rgb':[a*.35+e for a,e in zip(hit['albedo'],hit['emissive'])]} if hit else None)
        z.append(height);colors.append(pixel)
    return {'span':span,'side':res,'origin':p,'heights':z,'colors':colors},64

def screen_reflection(sample,camera,grid):
    d=sub(sample['pos'],camera['pos'])
    if not any(d):
        return None
    ray=reflect(unit(d),unit(sample['normal']))
    p=camera['pos']
    for step in range(1,33):
        q=add(sample['pos'],mul(ray,step*.75))
        col=int((q[0]-p[0]+grid['span'])//4)
        row=int((q[2]-p[2]+grid['span'])//4)
        if not 0<=col<grid['side'] or not 0<=row<grid['side']:
            return None
        h=grid['heights'][row][col]
        if h is not None and 0<=h-q[1]<=1.5:
            return {'step':step,'pixel':[col,row],**grid['colors'][row][col]}
    return None
