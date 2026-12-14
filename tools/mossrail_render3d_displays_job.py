"""Render each logical display independently; optional explicit local SDL output."""
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from mossrail_document import decode, encode, sha
from mossrail_render3d_displays import need, route, show_sdl
from mossrail_render3d_presentation_job import render_views


def run(w,job_path,format,desktop_preflight,show_seconds,sdl_dummy,display_index):
    raw=w.read(job_path)[0]
    job=decode(raw)
    common={"schema","scene","targets"}
    need(type(job) is dict and job.keys() in (common|{"views"},common|{"stereo"}) and
         job["schema"]=="mossrail.render3d.displays-job/v1","Invalid monitor routing job.")
    wants_sdl=sdl_dummy or show_seconds is not None
    need((not wants_sdl and not display_index) or (wants_sdl and format=="json" and display_index),
         "SDL output needs named --display-index bindings and JSON receipt.")
    indices={}
    for binding in display_index:
        chunks=binding.split("=")
        need(len(chunks)==2 and chunks[0] not in indices and chunks[1].isascii() and
             chunks[1].isdigit() and 1<=len(chunks[1])<=2,
             "Use TARGET=INDEX with distinct targets.")
        indices[chunks[0]]=int(chunks[1])
    frames,scene_pin=render_views(w,job)
    routed=route(frames,job["targets"],desktop=desktop_preflight)
    report=routed["report"]
    report.update(job_sha256=sha(raw),scene_sha256=scene_pin)
    if wants_sdl:
        report["sdl"]=show_sdl(routed,indices,0 if sdl_dummy else show_seconds,test_dummy=sdl_dummy)
    if format=="json":
        return encode(report)
    out=BytesIO()
    with ZipFile(out,"w") as z:
        for name,data in [("receipt.json",encode(report))]+[
            (key+".png",target["png"]) for key,target in sorted(routed["targets"].items())]:
            entry=ZipInfo(name)
            entry.compress_type=ZIP_DEFLATED
            entry.external_attr=0o644<<16
            z.writestr(entry,data)
    return out.getvalue()
