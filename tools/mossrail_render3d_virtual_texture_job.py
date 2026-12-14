"""Select bounded, pinned residents for the GL virtual texture table."""
from mossrail_document import decode, fail, sha
from mossrail_render3d_texture_stream import TextureStream


def need(ok,message):
    if not ok:
        fail("MR_RENDER3D_VIRTUAL_TEXTURE",message)


def prepare(workspace,desc):
    keys={"manifest","budget_bytes","mip","tiles","rect","cutoff"}
    need(type(desc) is dict and desc.keys()==keys and type(desc["tiles"]) is list and
         1<=len(desc["tiles"])<=32,"Invalid virtual texture binding.")
    raw=workspace.read(desc["manifest"],2*1024**2)[0]
    manifest=decode(raw)
    budget=desc["budget_bytes"]
    stream=TextureStream(workspace,manifest,budget)
    edge=manifest["page_size"]
    mip=desc["mip"]
    w,h=stream.dimensions(mip)
    nx,ny=(w+edge-1)//edge,(h+edge-1)//edge
    need(nx<=64 and ny<=64,"GPU texture page table is limited to 64 x 64 entries.")
    gpu_bytes=4*edge*edge*len(desc["tiles"])
    need(gpu_bytes<=budget,"Selected GPU page array exceeds the residency byte budget.")
    table=[-1]*(nx*ny)
    pages=[]
    for tile in desc["tiles"]:
        need(type(tile) is list and len(tile)==2 and type(tile[0]) is int and type(tile[1]) is int and
             0<=tile[0]<nx and 0<=tile[1]<ny,"Invalid resident virtual texture tile.")
        x,y=tile
        need(table[y*nx+x]<0,"Duplicate virtual texture tile.")
        table[y*nx+x]=len(pages)
        pages.append(stream.load(mip,x,y))
    need(type(desc["cutoff"]) in (int,float) and 0<desc["cutoff"]<=1,
         "Unmapped tiles require a positive alpha cutout.")
    data={"pages":pages,"table":table,"table_size":(nx,ny),"size":(w,h),"page_size":edge}
    report={"manifest_sha256":sha(raw),"mip":mip,"page_table_size":[nx,ny],
            "resident_tiles":desc["tiles"],"page_pins":[p.source_sha256 for p in pages],
            "bytes_texture_array":gpu_bytes,"missing_tile_rule":"transparent cutout",
            "stats":stream.stats()}
    return {"virtual":data,"rect":desc["rect"],"cutoff":desc["cutoff"]},report
