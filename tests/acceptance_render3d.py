"""One reproducible project-level §15 acceptance scenario, without external services."""
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
from zipfile import ZipFile

from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from mossrail_render3d_visibility import render_frame

ENV={"MESA_SHADER_CACHE_DISABLE":"true","LIBGL_ALWAYS_SOFTWARE":"1","EGL_PLATFORM":"surfaceless"}
os.environ.update(ENV)


def call(command,fixture,*flags):
    return subprocess.check_output([str(ROOT/"mossrail"),"render3d",command,"--job",
                                   f"fixtures/render3d/{fixture}.json",*flags],cwd=ROOT,timeout=35)


def report(fixture,command="visibility",*flags):
    return json.loads(call(command,fixture,*flags))


def colored(frame):
    return sum(n for i,n in frame["pixels"] if i)


def scenario():
    receipts={}
    def read(name,command="visibility",*flags):
        receipts[name]=report(name,command,*flags)
        return receipts[name]
    forward=read("maquette-forward")
    deferred=read("maquette-deferred")
    clustered=read("maquette-clustered")
    gpu_meshlets=read("maquette-meshlet-draw")
    sources=(forward,deferred,clustered,gpu_meshlets)
    assert len({d["object_ids_sha256"] for d in sources})==1
    assert deferred["deferred"]["sha256"]==forward["forward"]["sha256"]==gpu_meshlets["deferred"]["sha256"]
    assert "lighting" in [p["name"] for p in deferred["passes"]]
    assert forward["forward"]["peak_rgb"][0]>1 and forward["command"]==[12,2,0,0]
    assert clustered["forward_plus"]["compute"]["verified"] and clustered["forward_plus"]["stats"]["culled_pairs"]>0
    assert max(clustered["forward"]["peak_rgb"])>.05
    multi=gpu_meshlets["meshlet_draw"]
    assert multi["visible_records"]==8 and multi["records"]==20 and multi["shared_vertices"]==4
    assert [s["resident_bytes"] for s in gpu_meshlets["mesh_stream"]["steps"]]==[129,0,129]

    near=read("maquette-virtual-near")
    far=read("maquette-virtual-far")
    assert [i["id"] for i in near["virtual_geometry"]["cut"]]==["detail_a","detail_b"]
    assert [i["id"] for i in far["virtual_geometry"]["cut"]]==["root"]
    assert near["meshlet_draw"]["indices_submitted"]==48 and far["meshlet_draw"]["indices_submitted"]==12
    assert colored(near)>0 and colored(far)>0
    many=read("maquette-virtual-textured")
    sparse=read("maquette-virtual-textured-sparse")
    assert many["virtual_texture"]["stats"]["verified_loads"]==2 and sparse["virtual_texture"]["stats"]["verified_loads"]==1
    assert many["virtual_texture"]["bytes_texture_array"]==10368
    assert 0<colored(sparse)<colored(many)<colored(deferred)

    p=(1,0,0,0, 0,1,0,0, 0,0,-21/19,-1,0,0,-40/19,0)
    quad=[[-1,-1,0],[1,-1,0],[-1,1,0],[-1,1,0],[1,-1,0],[1,1,0]]
    scene=[(0,0,-2,1.5),(0,0,-9,1.5),(6,0,-9,1.5)]
    material={"base":[.5,.3,.2],"emissive":[0,0,0],"light_dir":[.3,.1,1],
              "radiance":[3,2,1],"roughness":.5,"metalness":.1}
    plain=render_frame(quad,scene,p,[0,0,0],30,[128,128],material)
    occlusion=render_frame(quad,scene,p,[0,0,0],30,[128,128],material,occluders=[0])
    assert occlusion["occlusion"]["culled_ids"]==[1] and occlusion["command"][1]==2
    assert plain["object_ids_le"]==occlusion["object_ids_le"] and plain["rgba16f_le"]==occlusion["rgba16f_le"]
    lobe_hashes={}
    variations={"standard":material,"clearcoat":dict(material,clearcoat=[.9,.23])}
    for name in ("anisotropic","hair","cloth","skin"):
        variations[name]=dict(material,surface={"model":name,"tangent":[1,0,0],"anisotropy":.65})
    for name,look in variations.items():
        frame=render_frame(quad,[(0,0,-3,1.5)],p,[0,0,0],30,[36,36],look,"deferred")
        assert all(all(v==v and abs(v)<65504 for v in sample) for sample in struct.iter_unpack("<4e",frame["rgba16f_le"]))
        lobe_hashes[name]=sha256(frame["rgba16f_le"]).hexdigest()
    assert len(set(lobe_hashes.values()))==6
    diffuse=read("maquette-subsurface")
    assert diffuse["subsurface"]["changed_pixels"]>0 and diffuse["object_ids_sha256"]==deferred["object_ids_sha256"]

    terrain=read("terrain-deferred")
    skinned=read("animation-deferred")
    assert terrain["terrain"]["triangles"]==32 and colored(terrain)>0
    assert skinned["animation"]["native_skin"] and skinned["animation"]["morph_weights_ppm"]["visemeA"]==300000
    assert colored(skinned)>0
    fx=read("maquette-post","post")
    assert fx["passes"]==["decal","optical","volume"]
    assert fx["effects"]["decals"]["coverage_pixels"]>0
    assert all(fx["effects"]["optical"]["by_kind"][k]>0 for k in ("blend","glass","water"))
    assert fx["effects"]["optical"]["occluded_fragments"]>0 and fx["effects"]["volumes"]["depth_limited_pixels"]>0
    assert len(set(fx["linear_rgba16f_sha256"].values()))==4
    wide=read("maquette-stereo-p3","present")
    p3=call("present","maquette-stereo-p3","--format","png")
    assert wide["output_color"]=="Display-P3" and b"cICP\x0c\x0d\x00\x01" in p3
    with Image.open(BytesIO(p3)) as im:
        assert im.size==(240,90) and im.crop((0,0,120,90)).tobytes()!=im.crop((120,0,240,90)).tobytes()
    display=read("maquette-displays","displays","--sdl-dummy","--display-index","left=0","--display-index","right=0")
    assert display["sdl"]["driver"]=="dummy" and not display["sdl"]["physical_display_verified"]
    screens={d["target"]:d["verified_rgba8_sha256"] for d in display["sdl"]["windows"]}
    assert len(set(screens.values()))==2 and all(screens[t["id"]]==t["rgba8_sha256"] for t in display["targets"])
    with ZipFile(BytesIO(call("displays","maquette-displays","--format","zip"))) as z:
        assert z.namelist()==["receipt.json","left.png","right.png"]
        assert all(sha256(z.read(t["id"]+".png")).hexdigest()==t["png_sha256"] for t in display["targets"])

    return {"ok":True,"scenario":"mossrail-render3d-headless-studio","backend":deferred["backend"]["renderer"],
            "forward_deferred_same_sha":deferred["deferred"]["sha256"],
            "cluster_assignments":clustered["forward_plus"]["stats"],
            "meshlet_records":{k:multi[k] for k in ("records","visible_records","shared_vertices")},
            "virtual_geometry_indices":[near["meshlet_draw"]["indices_submitted"],far["meshlet_draw"]["indices_submitted"]],
            "virtual_texture_residents":[many["virtual_texture"]["stats"]["verified_loads"],
                                         sparse["virtual_texture"]["stats"]["verified_loads"]],
            "actual_occluded_ids":occlusion["occlusion"]["culled_ids"],"surface_lobes":lobe_hashes,
            "subsurface_pixels":diffuse["subsurface"]["changed_pixels"],
            "volumetric_pixels":fx["effects"]["volumes"]["affected_pixels"],
            "decal_pixels":fx["effects"]["decals"]["coverage_pixels"],"optical":fx["effects"]["optical"]["by_kind"],
            "terrain_triangles":32,"skin_morph_ppm":300000,"display_p3_sha":wide["png_sha256"],
            "sdl_driver":display["sdl"]["driver"],"sdl_windows":len(screens),
            "native_engine_sha256":sha256((ROOT/"build/engine").read_bytes()).hexdigest()}


if __name__=="__main__":
    print(json.dumps(scenario(),ensure_ascii=False,separators=(",",":")))
