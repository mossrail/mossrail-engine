"""View-dependent virtual geometry cut, with pinned residency before actual meshlet drawing."""
import math

from mossrail_document import decode, sha
from mossrail_render3d_mesh_stream import Stream
from mossrail_render3d_virtual_geometry import select


def materialize(w,job,number_vector,need):
    spec=job["virtual_geometry"]
    need(type(spec) is dict and spec.keys()=={"hierarchy","budget_bytes","max_error_px"},
         "Invalid virtual geometry binding.")
    instances=job["instances"]
    need(type(instances) is list and len(instances)==1,
         "One translated virtual-geometry tree per draw is supported.")
    shift=number_vector(instances[0],4)[:3]
    m=number_vector(job["camera"],16)
    eye=number_vector(job["eye"],3)
    size=job["size"]
    need(type(size) is list and len(size)==2 and all(type(i) is int and 1<=i<=1024 for i in size),
         "Invalid virtual geometry viewport.")
    axis=[m[3+4*i] for i in range(3)]
    axis_length=math.hypot(*axis)
    need(abs(axis_length-1)<1e-5 and abs(sum(a*x for a,x in zip(axis,eye))+m[15])<1e-5,
         "Virtual geometry needs a symmetric perspective camera and its matching eye.")
    axis=[x/axis_length for x in axis]
    normal=[m[3+4*i]+m[2+4*i] for i in range(3)]
    plane_w=m[15]+m[14]
    length=math.hypot(*normal)
    scale_y=math.hypot(m[1],m[5],m[9])
    need(length>1e-8 and scale_y>1e-8 and
         sum(a*n/length for a,n in zip(axis,normal))>1-1e-6 and
         abs(sum(a*m[1+4*i] for i,a in enumerate(axis)))<1e-5,
         "Virtual geometry cannot derive near-plane and FOV from that projection.")
    near=-(sum(a*n for a,n in zip(eye,normal))+plane_w)/length
    fov=2*math.degrees(math.atan(1/scale_y))
    view={"eye":[a-b for a,b in zip(eye,shift)],"forward":axis,"near":near,
          "fov_y":fov,"viewport_height":size[1],"max_error_px":spec["max_error_px"]}
    source=w.read(spec["hierarchy"],512*1024)[0]
    hierarchy=decode(source)
    cut=select(hierarchy,view,spec["budget_bytes"])
    need(len(cut["cut"])<=32,"The selected virtual cut exceeds 32 mesh pages.")
    rows={r["id"]:r for r in hierarchy["nodes"]}
    names=[f"piece_{i}" for i in range(len(cut["cut"]))]
    descriptors={row["path"]:row for row in cut["pins"]}
    need(len({row["sha256"] for row in cut["pins"]})==len(descriptors),
         "Declare one canonical file path per exact virtual geometry pin.")
    members=[{"id":n,"levels":[descriptors[row["page"]]["sha256"]]} for n,row in zip(names,cut["cut"])]
    stream=Stream(w,{"pages":cut["pins"],"meshes":members,"budget_bytes":spec["budget_bytes"],
                     "steps":[names]})
    status=stream.step(names,stream.snapshot()["revision"])
    geometries=[]
    runtime_triangles=0
    for name,binding in zip(names,cut["cut"]):
        page=stream.geometry(name)
        need(page is not None,"A selected virtual geometry page is absent; partial cuts are not drawn.")
        node=rows[binding["id"]]
        need(all(math.dist(v,node["center"])<=node["radius"]+1e-7 for v in page["vertices"]),
             "Geometry page vertices exceed the cut node's declared sphere.")
        runtime_triangles+=len(page["triangles"])
        need(runtime_triangles<=12000,"Virtual cut exceeds the local triangle budget.")
        geometries.append(page)
    return geometries,sha(source),{"cut":cut["cut"],"bytes":cut["bytes"],"triangles":runtime_triangles,
                                  "residency":status,"view":view}
