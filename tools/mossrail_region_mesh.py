"""LOD terrain patch with exact global-coordinate border samples."""
from mossrail_document import fail

def mesh(rx,rz,cells,lod,sample):
    if not (type(rx) is type(rz) is type(cells) is type(lod) is int and 1<=cells<=128 and
            lod in (1,2,4) and cells%lod==0):
        fail('MR_REGION_MESH','Invalid region mesh size or LOD divisor.')
    ox,oz=rx*cells,rz*cells
    data={(x,z):sample(ox+x,oz+z) for z in range(cells+1) for x in range(cells+1)}
    holes={(x,z) for z in range(cells) for x in range(cells) if
           any(data[x+dx,z+dz].get('opening') for dx,dz in ((0,0),(1,0),(0,1),(1,1)))}
    step=1 if holes else lod
    vertices=[];triangles=[];index={}
    def vert(x,z):
        if (x,z) not in index:
            index[x,z]=len(vertices)
            vertices.append([ox+x,data[x,z]['height'],oz+z])
        return index[x,z]
    def ring(x,z,s,full):
        a,b,c,d=full
        return ([(x,z+i) for i in range(0,s,1 if a else s)]
                +[(x+i,z+s) for i in range(0,s,1 if b else s)]
                +[(x+s,z+s-i) for i in range(0,s,1 if c else s)]
                +[(x+s-i,z) for i in range(0,s,1 if d else s)])
    for z in range(0,cells,step):
        for x in range(0,cells,step):
            if (x,z) in holes:
                continue
            r=[vert(*p) for p in ring(x,z,step,(x==0,z+step==cells,x+step==cells,z==0))]
            if len(r)==4:
                a,b,c,d=r
                triangles.extend(([a,b,c],[a,c,d]))
            else:
                mid=vert(x+step//2,z+step//2)
                triangles.extend([mid,a,b] for a,b in zip(r,r[1:]+r[:1]))
    border=[vert(*p) for p in ring(0,0,cells,(True,True,True,True))]
    return {'vertices':vertices,'triangles':triangles,'border':border,'holes':len(holes),'cell_step':step}
