"""Read-only scene effects; all composition consumes genuine render3d buffers."""
from mossrail_document import decode, encode, sha
from mossrail_render3d_present import compose, dimensions, need
from mossrail_render3d_visibility import frame_job


SCHEMA="mossrail.render3d.post-job/v1"


def run(w,job_path,format):
    raw=w.read(job_path)[0]
    job=decode(raw)
    keys={"schema","base","profile"}
    need(type(job) is dict and keys<=job.keys()<=keys|{"layers","decals","volumes"} and
         job["schema"]==SCHEMA,"Invalid 3D effects plan.")
    source=w.read(job["base"])[0]
    scene=decode(source)
    need(type(scene) is dict and {"size","camera","eye","material"}<=scene.keys() and
         scene["material"] is not None,"An opaque HDR render base is required.")
    width,height=dimensions(scene["size"])
    effects={}
    passes=[]
    layers=job.get("layers",[])
    decals=job.get("decals",[])
    volumes=job.get("volumes",[])
    need(type(layers) is list and len(layers)<=6 and type(decals) is list and len(decals)<=12 and
         type(volumes) is list and len(volumes)<=12 and
         width*height*(1+len(layers)+len(decals)+len(volumes))<=2*1024**2,
         "Post-process workload exceeds bounds.")
    frame,_,_=frame_job(w,scene,read_depth=True)
    hashes={"base":sha(frame["rgba16f_le"])}
    if decals:
        from mossrail_render3d_decals import compose as project_decals
        from mossrail_render3d_texture_stream import TextureStream
        bound=[]; streams={}
        for record in decals:
            needed={"id","lo","hi","axis","opacity","texture"}
            need(type(record) is dict and record.keys()==needed,"Invalid decal binding.")
            src=record["texture"]
            need(type(src) is dict and src.keys()=={"manifest","budget_bytes","page"} and
                 type(src["manifest"]) is str and type(src["budget_bytes"]) is int and
                 type(src["page"]) is list and len(src["page"])==3,"Invalid decal texture page binding.")
            key=(src["manifest"],src["budget_bytes"])
            if key not in streams:
                streams[key]=TextureStream.from_manifest(w,*key)
            page=streams[key].load(*src["page"])
            bound.append({**{k:v for k,v in record.items() if k!="texture"},"page":page})
        result=project_decals(frame,scene["camera"],bound)
        frame=result["frame"]
        effects["decals"]=result["report"]
        hashes["decals"]=sha(frame["rgba16f_le"])
        passes.append("decal")
    if layers:
        from mossrail_render3d_optical import compose as optical
        rasterized=[]
        for row in layers:
            need(type(row) is dict and row.keys()=={"scene","material"},"Invalid optical layer binding.")
            layer=decode(w.read(row["scene"])[0])
            need(type(layer) is dict and all(layer.get(k)==scene[k] for k in ("size","camera","eye")),
                 "Optical layers must share the base camera, viewport and eye exactly.")
            opt,_source,_index=frame_job(w,layer,read_depth=True)
            rasterized.append({"frame":opt,"material":row["material"]})
        frame=optical(frame,rasterized)
        effects["optical"]=frame["optical"]
        hashes["optical"]=sha(frame["rgba16f_le"])
        passes.append("optical")
    if volumes:
        from mossrail_render3d_volume import compose as integrate_volume
        frame,effects["volumes"]=integrate_volume(frame,scene["camera"],volumes)
        hashes["volumes"]=sha(frame["rgba16f_le"])
        passes.append("volume")
    result=compose({"main":frame},job["profile"])
    if format=="png":
        return result["png"]
    return encode({**result["report"],"job_sha256":sha(raw),"scene_sha256":sha(source),
                   "linear_rgba16f_sha256":hashes,"passes":passes,"effects":effects})
