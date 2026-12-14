"""Bind public renderer buffers to multi-camera presentation without filesystem writes."""
from mossrail_document import decode, encode, sha
from mossrail_render3d_present import ID, MAX_PIXELS, compose, dimensions, need, stereo
from mossrail_render3d_visibility import frame_job


def render_views(w, job):
    """Render authored camera overrides once for later output routing."""
    scene_bytes = w.read(job["scene"])[0]
    scene = decode(scene_bytes)
    need(type(scene) is dict and {"size","camera","eye","material"}<=scene.keys() and
         scene["material"] is not None, "An HDR render scene is required for presentation.")
    source_size = dimensions(scene["size"])
    if "stereo" in job:
        params = job["stereo"]
        need(type(params) is dict and params.keys()=={"right","separation"},"Invalid stereo declaration.")
        views = stereo(scene["camera"],scene["eye"],**params)
    else:
        rows = job["views"]
        need(type(rows) is list and 1<=len(rows)<=8,"Use one to eight named views.")
        views = {}
        for row in rows:
            need(type(row) is dict and row.keys()=={"id","camera","eye"} and type(row["id"]) is str and
                 ID.fullmatch(row["id"]) and row["id"] not in views, "Invalid or duplicate camera view.")
            views[row["id"]] = {k:row[k] for k in ("camera","eye")}
    need(len(views)*source_size[0]*source_size[1]<=2*MAX_PIXELS,
         "View work exceeds the total pixel budget.")
    frames = {name: frame_job(w,{**scene,**override})[0] for name,override in views.items()}
    return frames,sha(scene_bytes)


def run(w,job_path,format):
    raw = w.read(job_path)[0]
    job = decode(raw)
    common = {"schema","scene","profile"}
    need(type(job) is dict and job.keys() in (common | {"views"},common | {"stereo"}) and
         job["schema"]=="mossrail.render3d.present-job/v1","Invalid 3D presentation job.")
    frames, scene_pin=render_views(w,job)
    out = compose(frames,job["profile"])
    if format=="png":
        return out["png"]
    report = out["report"]
    report.update(job_sha256=sha(raw),scene_sha256=scene_pin,
                  views={name:{"command":frame["command"],"ids_sha256":sha(frame["object_ids_le"])}
                         for name,frame in frames.items()})
    return encode(report)
