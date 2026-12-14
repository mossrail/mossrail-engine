"""Headless GPU visibility and indirect instancing for a batch sharing one mesh.

The integer target encodes source instance IDs; an optional linear HDR target
uses an opaque forward GGX material.
The camera matrix is column-major OpenGL clip-space (positive W in front).
"""
import ctypes as C
import math
import struct

from mossrail_document import fail
from mossrail_render3d_graph import Pass, compile_schedule, execute
from mossrail_render3d_material_lobes import GLSL as MATERIAL_LOBES, MODES
from mossrail_shader_compute import egl_context, bindings

I, U, F, P, S, B = C.c_int, C.c_uint, C.c_float, C.c_void_p, C.c_char_p, C.c_ubyte
PI, PU, PF = C.POINTER(I), C.POINTER(U), C.POINTER(F)
SSBO, INDIRECT, ARRAY = 0x90D2, 0x8F3F, 0x8892
HEADER = b"#version 430 core\n"
CAMERA = b"""
uniform mat4 camera;
layout(std430,binding=0) readonly buffer Centers { vec4 bounds[]; };
layout(std430,binding=2) buffer Visible { uint ids[]; };
"""
VISIBILITY = HEADER + CAMERA + b"""
layout(local_size_x=64) in;
layout(std430,binding=1) buffer Marks { uint marks[]; };
uniform uint instances;
uniform vec3 eye;
uniform float max_distance;
void main(){
    uint i=gl_GlobalInvocationID.x;
    if(i>=instances) return;
    vec4 b=bounds[i], p=vec4(b.xyz,1);
    bool keep=b.w>=0 && distance(eye,b.xyz)<=max_distance+b.w;
    for(int axis=0;axis<3;axis++){
        for(int s=-1;s<=1;s+=2){
            vec4 plane=vec4(camera[0][3]+s*camera[0][axis],
                            camera[1][3]+s*camera[1][axis],
                            camera[2][3]+s*camera[2][axis],
                            camera[3][3]+s*camera[3][axis]);
            float radius=b.w*length(plane.xyz);
            keep=keep && dot(plane,p)>=-radius-0.00001*max(1.0,radius);
        }
    }
    marks[i]=keep ? 1u : 0u;
}
"""
COMPACT = HEADER + b"""
layout(local_size_x=1) in;
layout(std430,binding=1) readonly buffer Marks { uint marks[]; };
layout(std430,binding=2) writeonly buffer Visible { uint ids[]; };
layout(std430,binding=3) buffer Command { uint args[]; };
uniform uint instances;
uniform uint vertices;
void main(){
    uint n=0;
    for(uint i=0;i<instances;i++) if(marks[i]!=0u) ids[n++]=i;
    args[0]=vertices; args[1]=n; args[2]=0u; args[3]=0u;
}
"""
VERTEX = HEADER + CAMERA + b"""
layout(location=0) in vec3 point;
flat out uint object_id;
out vec3 world;
void main(){
    uint id=ids[gl_InstanceID];
    world=point+bounds[id].xyz;
    gl_Position=camera*vec4(world,1);
    object_id=id+1u;
}
"""
FRAGMENT = HEADER + b"""
flat in uint object_id;
layout(location=0) out uint pixel;
void main(){pixel=object_id;}
"""
SURFACE = b"""
uniform sampler2D surface_texture;
uniform vec4 surface_rect;
uniform float surface_cutoff;
#ifdef VIRTUAL_TEXTURE
uniform sampler2DArray physical_pages;
uniform isampler2D virtual_table;
uniform ivec2 virtual_size;
uniform int virtual_edge;
#endif
vec4 planar_texel(vec3 world){
    vec2 uv=(world.xy-surface_rect.xy)*surface_rect.zw;
    uv.y=1.0-uv.y;
#ifdef VIRTUAL_TEXTURE
    ivec2 p=min(ivec2(clamp(uv,0.0,1.0)*vec2(virtual_size)),virtual_size-1);
    ivec2 tile=p/virtual_edge;
    int layer=texelFetch(virtual_table,tile,0).r;
    if(layer<0) return vec4(0);
    return texelFetch(physical_pages,ivec3(p-tile*virtual_edge,layer),0);
#else
    return texture(surface_texture,uv);
#endif
}
"""
BRDF = MATERIAL_LOBES + b"""uniform vec3 eye_pos;
uniform vec3 base;
uniform vec3 emissive;
uniform vec3 light_dir;
uniform vec3 radiance;
uniform float roughness;
uniform float metalness;
uniform float coat_weight;
uniform float coat_roughness;
uniform int surface_model;
uniform vec3 surface_tangent;
uniform float surface_anisotropy;
uniform bool diffuse_only;
const float PI=3.14159265359;
vec3 unit(vec3 u) {return u*inversesqrt(max(1e-13,dot(u,u)));}
float gv(float n,float a2) {return 2*n/max(1e-6,n+sqrt(a2+(1-a2)*n*n));}
vec3 light_brdf(vec3 world,vec3 face,vec3 incoming,vec3 energy,vec3 albedo){

    vec3 n=unit(face);
    vec3 v=unit(eye_pos-world);
    if(dot(n,v)<0) n=-n;
    vec3 l=unit(incoming), h=unit(v+l);
    float nl=max(0,dot(n,l)), nv=max(0,dot(n,v)), nh=max(0,dot(n,h));
    float vh=clamp(dot(v,h),0,1);
    float a=roughness*roughness, a2=a*a, dd=nh*nh*(a2-1)+1;
    float dist=a2/(PI*max(1e-10,dd*dd));
    vec3 f0=mix(vec3(.04),albedo,metalness);
    vec3 f=f0+(1-f0)*pow(1-vh,5);
    vec3 spec=dist*gv(nl,a2)*gv(nv,a2)*f/max(1e-6,4*nl*nv);
    vec3 diff=(1-f)*(1-metalness)*albedo/PI;
    if(surface_model>0){
        vec3 special=mr_material_lobe(surface_model,albedo,n,v,l,h,surface_tangent,
                                      roughness,metalness,surface_anisotropy);
        if(surface_model==4) diff=special*(1.0-f)*(1.0-metalness);
        else spec=special;
    }
    float ca=coat_roughness*coat_roughness, ca2=ca*ca;
    float cd=nh*nh*(ca2-1)+1.0;
    float cf=.04+.96*pow(1.0-vh,5.0);
    float coat=ca2*gv(nl,ca2)*gv(nv,ca2)*cf/(PI*max(1e-10,cd*cd)*max(1e-6,4*nl*nv));
    if(diffuse_only) return nl*energy*((1.0-coat_weight*cf)*diff);
    return nl*energy*((1.0-coat_weight*cf)*(diff+spec)+coat_weight*coat);
}
"""
PBR = HEADER + BRDF + SURFACE + b"""
flat in uint object_id;
in vec3 world;
layout(location=0) out uint pixel;
layout(location=1) out vec4 hdr;
void main(){
    vec3 face=cross(dFdx(world),dFdy(world));
    vec3 albedo=base;
#ifdef HAVE_TEXTURE
    vec4 tx=planar_texel(world);
    if(tx.a<surface_cutoff) discard;
    albedo*=tx.rgb;
#endif
    pixel=object_id;
    hdr=vec4(emissive+light_brdf(world,face,light_dir,radiance,albedo),1);
}
"""
GBUFFER = HEADER + SURFACE + b"""
flat in uint object_id;
in vec3 world;
layout(location=0) out uint pixel;
layout(location=1) out vec4 location;
layout(location=2) out vec4 normal;
void main(){
    vec3 face=cross(dFdx(world),dFdy(world));
#ifdef HAVE_TEXTURE
    if(planar_texel(world).a<surface_cutoff) discard;
#endif
    pixel=object_id;
    location=vec4(world,1);
    normal=vec4(face,0);
}
"""
FULLSCREEN = HEADER + b"""
void main(){
    vec2 corner=vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
    gl_Position=vec4(corner*2.0-1.0,0,1);
}
"""
DEFERRED = HEADER + BRDF + SURFACE + b"""
uniform sampler2D location_buffer;
uniform sampler2D normal_buffer;
layout(location=0) out vec4 hdr;
void main(){
    ivec2 uv=ivec2(gl_FragCoord.xy);
    vec4 world=texelFetch(location_buffer,uv,0);
    if(world.w==0.0) {hdr=vec4(0); return;}
    vec3 albedo=base;
#ifdef HAVE_TEXTURE
    albedo*=planar_texel(world.xyz).rgb;
#endif
    hdr=vec4(emissive+light_brdf(world.xyz,texelFetch(normal_buffer,uv,0).xyz,light_dir,radiance,albedo),1);
}
"""

CLUSTERED = HEADER + BRDF + SURFACE + b"""
flat in uint object_id;
in vec3 world;
layout(location=0) out uint pixel;
layout(location=1) out vec4 hdr;
layout(std430,binding=4) readonly buffer Offsets { uint local_offset[]; };
layout(std430,binding=5) readonly buffer Assigned { uint local_assignment[]; };
struct LocalLight { vec4 sphere; vec4 energy; };
layout(std430,binding=6) readonly buffer Lighting { LocalLight point_light[]; };
uniform ivec3 grid;
uniform vec2 frustum;
uniform vec2 viewport_size;
void main(){
    vec3 face=cross(dFdx(world),dFdy(world));
    vec3 albedo=base;
#ifdef HAVE_TEXTURE
    vec4 tx=planar_texel(world);
    if(tx.a<surface_cutoff) discard;
    albedo*=tx.rgb;
#endif
    pixel=object_id;
    vec3 color=emissive+light_brdf(world,face,light_dir,radiance,albedo);
    vec3 t=vec3(gl_FragCoord.x/viewport_size.x,1.0-gl_FragCoord.y/viewport_size.y,
                (eye_pos.z-world.z-frustum.x)/(frustum.y-frustum.x));
    ivec3 q=clamp(ivec3(t*vec3(grid)),ivec3(0),grid-1);
    int cluster=(q.z*grid.y+q.y)*grid.x+q.x;
    for(uint j=local_offset[cluster];j<local_offset[cluster+1];++j){
        LocalLight p=point_light[local_assignment[j]];
        vec3 delta=p.sphere.xyz-world;
        float d=length(delta)/p.sphere.w;
        if(d<1.0){
            float fade=1.0-d*d;
            color+=light_brdf(world,face,delta,p.energy.xyz*fade*fade,albedo);
        }
    }
    hdr=vec4(color,1);
}
"""


def _cluster_data(spec, matrix, eye):
    from mossrail_render3d_forward_plus import build, number

    _need(type(spec) is dict and spec.keys()=={"camera","grid","lights"},
          "Invalid Forward+ description.")
    params = spec["camera"]
    _need(type(params) is dict and params.keys()=={"near","far","fov_y","aspect"} and
          all(number(params[k],a,b) for k,a,b in
              (("near",.001,128),("far",.001,128),("fov_y",5,130),("aspect",.25,4))) and
          params["near"]<params["far"], "Invalid Forward+ camera.")
    n,f=params["near"],params["far"]
    sy=1/math.tan(math.radians(params["fov_y"])/2)
    sx=sy/params["aspect"]
    a,b=-(f+n)/(f-n),-2*f*n/(f-n)
    x,y,z=eye
    expected=(sx,0,0,0, 0,sy,0,0, 0,0,a,-1, -x*sx,-y*sy,b-z*a,z)
    _need(all(math.isclose(q,p,rel_tol=1e-6,abs_tol=1e-6) for q,p in zip(matrix,expected)),
          "Forward+ requires the declared perspective with a translated -Z view.")
    _need(type(spec["lights"]) is list and len(spec["lights"])<=128, "Invalid Forward+ light list.")
    spheres, radiance = [],{}
    for light in spec["lights"]:
        _need(type(light) is dict and light.keys()=={"id","position","radius","radiance"} and
              type(light["id"]) is str and light["id"] not in radiance,"Invalid local point light.")
        lx,ly,lz=_floats(light["position"],3)
        length,=_floats([light["radius"]],1)
        energy=_floats(light["radiance"],3)
        _need(all(k>=0 for k in energy),"Point-light radiance must be nonnegative.")
        spheres.append({"id":light["id"],"position":[lx-x,ly-y,z-lz],"radius":length})
        radiance[light["id"]]=(lx,ly,lz,length,*energy,0)
    _need(all(sum(light[k] for light in radiance.values())<=16 for k in (4,5,6)),
          "Sum of local-light radiance exceeds the linear HDR budget.")
    compact=build(params,spec["grid"],spheres,gpu=True)
    return compact,[q for i in compact["light_ids"] for q in radiance[i]],(n,f)



def _need(ok, message):
    if not ok:
        fail("MR_RENDER3D_VISIBILITY", message)


def _floats(values, count):
    _need(isinstance(values, (list, tuple)) and len(values) == count, "Invalid vector length.")
    _need(all(type(x) in (int, float) and abs(x) <= 1e8 for x in values),
          "Vector values must be finite and bounded.")
    return tuple(float(x) for x in values)


def render_visibility(vertices, instances, camera, eye, max_distance, size=(64, 64), material=None, mode="forward", *, allowed=None, read_depth=False, forward_plus=None, texture=None, read_normals=False, meshlet_gpu=None, diffuse_only=False):
    """Return bottom-up source IDs, including zero for undrawn pixels."""
    _need(isinstance(vertices, (list, tuple)) and 3 <= len(vertices) <= 36000 and
          len(vertices) % 3 == 0, "Expected a bounded, nonempty triangle list.")
    mesh = tuple(_floats(v, 3) for v in vertices)
    _need(isinstance(instances, (list, tuple)) and len(instances) <= 4096,
          "Expected at most 4096 translated instances.")
    scene = tuple(_floats(v, 4) for v in instances)
    radius = max(math.hypot(*v) for v in mesh)
    _need(all(v[3] >= radius for v in scene), "Bounds must contain every mesh vertex.")
    _need(allowed is None or (type(allowed) in (list,tuple,set) and
          all(type(i) is int and 0 <= i < len(scene) for i in allowed)), "Invalid visibility mask.")
    if allowed is not None:
        allowed = set(allowed)
        scene = tuple(row if i in allowed else (*row[:3],-1.) for i,row in enumerate(scene))

    matrix = _floats(camera, 16)
    _need(all(any(matrix[col * 4 + row] != 0 for col in range(4)) for row in range(4)),
          "Camera matrix contains an empty row.")
    position = _floats(eye, 3)
    limit, = _floats([max_distance], 1)
    _need(limit > 0, "Maximum distance must be positive.")
    _need(isinstance(size, (list, tuple)) and len(size) == 2 and
          all(type(n) is int and 1 <= n <= 1024 for n in size), "Target is limited to 1024 x 1024.")
    width, height = size
    _need(mode in ("forward","deferred") and (mode!="deferred" or material is not None),
          "Deferred mode requires an opaque material.")
    deferred = mode=="deferred"
    _need(not read_normals or deferred,"The normal attachment requires the deferred geometry pass.")
    _need(forward_plus is None or (material is not None and not deferred),
          "Forward+ needs an opaque forward material.")
    clustered = forward_plus is not None
    _need(texture is None or material is not None,"A streamed base texture needs an opaque material.")
    if texture is not None:
        from mossrail_render3d_texture_stream import Page
        _need(type(texture) is dict and texture.keys() in
              ({"page","rect","cutoff"},{"virtual","rect","cutoff"}),"Invalid prepared texture page.")
        sparse="virtual" in texture
        if sparse:
            virtual=texture["virtual"]
        else:
            tex_page=texture["page"]
            _need(isinstance(tex_page,Page),"Expected an immutable RGBA page.")
        tx,ty,tw,th=_floats(texture["rect"],4)
        cutoff,=_floats([texture["cutoff"]],1)
        _need(tw>=.0001 and th>=.0001 and 0<=cutoff<=1,"Invalid texture scale or alpha threshold.")



    if material is not None:
        keys={"base","emissive","light_dir","radiance","roughness","metalness"}
        _need(type(material) is dict and keys<=material.keys()<=keys | {"clearcoat","surface"},
              "Invalid opaque material.")
        weight,coat_rough=_floats(material.get("clearcoat",(0.,.2)),2)
        _need(0<=weight<=1 and .12<=coat_rough<=1,"Invalid clearcoat layer.")
        surface=material.get("surface",{"model":"default","tangent":[1,0,0],"anisotropy":0.0})
        _need(type(surface) is dict and surface.keys()=={"model","tangent","anisotropy"} and
              type(surface["model"]) is str and surface["model"] in MODES,"Invalid surface lobe.")
        tangent=_floats(surface["tangent"],3)
        anisotropy,=_floats([surface["anisotropy"]],1)
        _need(-.9<=anisotropy<=.9 and .0001<=math.hypot(*tangent)<=10,"Invalid surface tangent or anisotropy.")
        material_model=MODES[surface["model"]]


        quantities = {}
        for key in ("base","emissive","light_dir","radiance"):
            quantities[key] = _floats(material[key],3)
        roughness, metalness = _floats([material["roughness"],material["metalness"]],2)
        _need(.12 <= roughness <= 1 and 0 <= metalness <= 1 and
              all(0 <= x <= 1 for x in quantities["base"]) and
              all(0 <= x <= 16 for k in ("emissive","radiance") for x in quantities[k]) and
              .0001 <= math.hypot(*quantities["light_dir"]) <= 10,
              "Opaque material values exceed allowed ranges.")
    cluster_data = _cluster_data(forward_plus,matrix,position) if clustered else None
    using_meshlets=meshlet_gpu is not None
    if using_meshlets:
        from mossrail_render3d_meshlet_draw import pack,select_gpu
        _need(type(meshlet_gpu) is dict and meshlet_gpu.keys()=={"max_vertices","max_triangles"},
              "Invalid GPU meshlet limits.")
        remap={}; indexed=[]; ordered=[]
        for v in mesh:
            if v not in remap:
                remap[v]=len(ordered)
                ordered.append(v)
            indexed.append(remap[v])
        packed=pack(ordered,[indexed[i:i+3] for i in range(0,len(indexed),3)],**meshlet_gpu)
        if scene:
            selection=select_gpu(packed,[d[:3] for d in scene],matrix,position,limit)
            records=selection["records"]
            if allowed is not None:
                for row in records:
                    if row[4] not in allowed:
                        row[0]=row[1]=0
            selected=sorted({r[4] for r in records if r[0]})
        else:
            selection={"backend":None,"fields":["count","instance_count","first_index","base_vertex","base_instance"]}
            records,selected=[],[]

    with egl_context("desktop") as (lib, backend):
        g = bindings(lib, {
            "glCreateShader": (U,U), "glShaderSource": (None,U,I,C.POINTER(S),PI),
            "glCompileShader": (None,U), "glGetShaderiv": (None,U,U,PI),
            "glGetShaderInfoLog": (None,U,I,PI,P), "glDeleteShader": (None,U),
            "glCreateProgram": (U,), "glAttachShader": (None,U,U), "glLinkProgram": (None,U),
            "glGetProgramiv": (None,U,U,PI), "glGetProgramInfoLog": (None,U,I,PI,P),
            "glDeleteProgram": (None,U), "glUseProgram": (None,U),
            "glGetUniformLocation": (I,U,S), "glUniform1ui": (None,I,U), "glUniform1i": (None,I,I),
            "glUniform1f": (None,I,F), "glUniform3f": (None,I,F,F,F),
            "glUniform3i": (None,I,I,I,I), "glUniform2f": (None,I,F,F),
            "glUniform2i": (None,I,I,I),
            "glUniform4f": (None,I,F,F,F,F),
            "glUniformMatrix4fv": (None,I,I,B,PF),
            "glGenBuffers": (None,I,PU), "glDeleteBuffers": (None,I,PU),
            "glBindBuffer": (None,U,U), "glBindBufferBase": (None,U,U,U),
            "glBufferData": (None,U,C.c_ssize_t,P,U), "glGetBufferSubData": (None,U,C.c_ssize_t,C.c_ssize_t,P),
            "glDispatchCompute": (None,U,U,U), "glMemoryBarrier": (None,U),
            "glGenVertexArrays": (None,I,PU), "glDeleteVertexArrays": (None,I,PU),
            "glBindVertexArray": (None,U), "glEnableVertexAttribArray": (None,U),
            "glVertexAttribPointer": (None,U,I,U,B,I,P),
            "glVertexAttribIPointer": (None,U,I,U,I,P), "glVertexAttribDivisor": (None,U,U),
            "glGenRenderbuffers": (None,I,PU), "glBindRenderbuffer": (None,U,U),
            "glRenderbufferStorage": (None,U,U,I,I), "glDeleteRenderbuffers": (None,I,PU),
            "glGenFramebuffers": (None,I,PU), "glBindFramebuffer": (None,U,U),
            "glFramebufferRenderbuffer": (None,U,U,U,U), "glCheckFramebufferStatus": (U,U),
            "glDeleteFramebuffers": (None,I,PU), "glViewport": (None,I,I,I,I),
            "glClearBufferuiv": (None,U,I,PU), "glClearBufferfv": (None,U,I,PF),
            "glEnable": (None,U), "glDisable": (None,U),
            "glDrawArraysIndirect": (None,U,P), "glDrawArrays": (None,U,I,I),
            "glMultiDrawElementsIndirect": (None,U,U,P,I,I),
            "glGenTextures": (None,I,PU), "glDeleteTextures": (None,I,PU),
            "glActiveTexture": (None,U), "glBindTexture": (None,U,U),
            "glTexStorage2D": (None,U,I,U,I,I), "glTexParameteri": (None,U,U,I),
            "glTexSubImage2D": (None,U,I,I,I,I,I,U,U,P),
            "glTexStorage3D": (None,U,I,U,I,I,I),
            "glTexSubImage3D": (None,U,I,I,I,I,I,I,I,U,U,P),
            "glFramebufferTexture2D": (None,U,U,U,U,I),
            "glDrawBuffers": (None,I,PU), "glReadBuffer": (None,U),
            "glReadPixels": (None,I,I,I,I,U,U,P), "glGetError": (U,),
        })
        shaders, programs = [], []
        nrb = 2 if material is None else 3
        nb=(8 if clustered else 5)+(3 if using_meshlets else 0)
        buffers, rb = (U*nb)(), (U*nrb)()
        vao, fb, lighting_fb = U(), U(), U()
        gbuffers = (U*2)()
        tex_handle,table_handle=U(),U()

        def check(object_id, what, status):
            ok = I()
            g[f"glGet{what}iv"](object_id,status,C.byref(ok))
            if not ok.value:
                log = C.create_string_buffer(2048)
                g[f"glGet{what}InfoLog"](object_id, len(log), None, log)
                _need(False, f"{what} failed: {log.value.decode(errors='replace')}")

        def program(*stages):
            p = g["glCreateProgram"]()
            _need(p, "Could not allocate shader program.")
            programs.append(p)
            for stage, source in stages:
                shader = g["glCreateShader"](stage)
                _need(shader, "Could not allocate shader.")
                shaders.append(shader)
                src, length = S(source), I(len(source))
                g["glShaderSource"](shader,1,C.byref(src),C.byref(length))
                g["glCompileShader"](shader)
                check(shader,"Shader",0x8B81)
                g["glAttachShader"](p,shader)
            g["glLinkProgram"](p)
            check(p,"Program",0x8B82)
            return p

        def uniform(p,name):
            address = g["glGetUniformLocation"](p,name)
            _need(address >= 0, "Required shader uniform is missing.")
            return address

        def buffer(target, name, size_bytes, data=None):
            g["glBindBuffer"](target, name)
            g["glBufferData"](target, size_bytes, data, 0x88EA)

        def error(stage):
            value = g["glGetError"]()
            _need(not value, f"{stage}: GL error {value:#06x}.")

        def material_uniforms(p):
            g["glUniform3f"](uniform(p,b"eye_pos"),*position)
            for name, vec in quantities.items():
                g["glUniform3f"](uniform(p,name.encode("ascii")),
                                  *((0.,0.,0.) if diffuse_only and name=="emissive" else vec))
            g["glUniform1i"](uniform(p,b"diffuse_only"),int(bool(diffuse_only)))
            g["glUniform1f"](uniform(p,b"roughness"),roughness)
            g["glUniform1f"](uniform(p,b"metalness"),metalness)
            g["glUniform1f"](uniform(p,b"coat_weight"),weight)
            g["glUniform1f"](uniform(p,b"coat_roughness"),coat_rough)
            g["glUniform1i"](uniform(p,b"surface_model"),material_model)
            g["glUniform3f"](uniform(p,b"surface_tangent"),*tangent)
            g["glUniform1f"](uniform(p,b"surface_anisotropy"),anisotropy)


        def texture_uniforms(p,with_cutoff):
            g["glActiveTexture"](0x84C2)
            g["glBindTexture"](0x8C1A if sparse else 0x0DE1,tex_handle)
            if sparse:
                g["glUniform1i"](uniform(p,b"physical_pages"),2)
                g["glActiveTexture"](0x84C3)
                g["glBindTexture"](0x0DE1,table_handle)
                g["glUniform1i"](uniform(p,b"virtual_table"),3)
                g["glUniform2i"](uniform(p,b"virtual_size"),*virtual["size"])
                g["glUniform1i"](uniform(p,b"virtual_edge"),virtual["page_size"])
            else:
                g["glUniform1i"](uniform(p,b"surface_texture"),2)
            g["glUniform4f"](uniform(p,b"surface_rect"),tx,ty,1/tw,1/th)
            if with_cutoff:
                g["glUniform1f"](uniform(p,b"surface_cutoff"),cutoff)

        def variant(source):
            if texture is None:
                return source
            flags=b"#define HAVE_TEXTURE 1\n"
            if sparse:
                flags+=b"#define VIRTUAL_TEXTURE 1\n"
            return HEADER+flags+source[len(HEADER):]

        try:
            cull = program((0x91B9,VISIBILITY))
            compact = program((0x91B9,COMPACT))
            geometry_fs = GBUFFER if deferred else (CLUSTERED if clustered else FRAGMENT if material is None else PBR)
            vert = VERTEX
            if using_meshlets:
                vert=vert.replace(b"flat out uint object_id;",b"layout(location=1) in uint uid;\nflat out uint object_id;")
                vert=vert.replace(b"uint id=ids[gl_InstanceID];",b"uint id=uid;")
            draw = program((0x8B31,vert), (0x8B30,variant(geometry_fs)))
            lighting = program((0x8B31,FULLSCREEN), (0x8B30,variant(DEFERRED))) if deferred else None
            if texture is not None:
                g["glGenTextures"](1,C.byref(tex_handle))
                g["glActiveTexture"](0x84C2)
                target=0x8C1A if sparse else 0x0DE1
                g["glBindTexture"](target,tex_handle)
                if sparse:
                    edge=virtual["page_size"]
                    g["glTexStorage3D"](target,1,0x8C43,edge,edge,len(virtual["pages"]))
                    for layer,page in enumerate(virtual["pages"]):
                        raw=(B*len(page.rgba)).from_buffer_copy(page.rgba)
                        g["glTexSubImage3D"](target,0,0,0,layer,page.width,page.height,1,0x1908,0x1401,raw)
                else:
                    g["glTexStorage2D"](target,1,0x8C43,tex_page.width,tex_page.height)
                    raw=(B*len(tex_page.rgba)).from_buffer_copy(tex_page.rgba)
                    g["glTexSubImage2D"](target,0,0,0,tex_page.width,tex_page.height,0x1908,0x1401,raw)
                for key,value in ((0x2800,0x2600),(0x2801,0x2600),(0x2802,0x812F),(0x2803,0x812F)):
                    g["glTexParameteri"](target,key,value)
                if sparse:
                    g["glGenTextures"](1,C.byref(table_handle))
                    g["glActiveTexture"](0x84C3)
                    g["glBindTexture"](0x0DE1,table_handle)
                    ww,hh=virtual["table_size"]
                    g["glTexStorage2D"](0x0DE1,1,0x8235,ww,hh)
                    table=(I*(ww*hh))(*virtual["table"])
                    g["glTexSubImage2D"](0x0DE1,0,0,0,ww,hh,0x8D94,0x1404,table)
                    g["glTexParameteri"](0x0DE1,0x2800,0x2600)
                    g["glTexParameteri"](0x0DE1,0x2801,0x2600)
                error("Pinned color page upload")
            g["glGenBuffers"](nb,buffers)
            count = len(scene)
            bounds = (F*(max(count,1)*4))(*(x for row in scene for x in row))
            vertex_data=packed["vertices"] if using_meshlets else mesh
            mesh_data = (F*(len(vertex_data)*3))(*(x for row in vertex_data for x in row))
            matrix_data = (F*16)(*matrix)
            buffer(SSBO,buffers[0],C.sizeof(bounds),bounds)
            buffer(SSBO,buffers[1],max(count,1)*4)
            buffer(SSBO,buffers[2],max(count,1)*4)
            buffer(SSBO,buffers[3],16)
            for i in range(4):
                g["glBindBufferBase"](SSBO,i,buffers[i])
            if clustered:
                clusters,lights,frustum=cluster_data
                uploads=(clusters["offsets"], clusters["light_indices"], lights)
                for slot,val,form in zip(range(4,7),uploads,(U,U,F)):
                    data=(form*max(1,len(val)))(*val)
                    buffer(SSBO,buffers[slot+1],C.sizeof(data),data)
                    g["glBindBufferBase"](SSBO,slot,buffers[slot+1])
            def visibility():
                g["glUseProgram"](cull)
                g["glUniformMatrix4fv"](uniform(cull,b"camera"),1,0,matrix_data)
                g["glUniform3f"](uniform(cull,b"eye"),*position)
                g["glUniform1f"](uniform(cull,b"max_distance"),limit)
                g["glUniform1ui"](uniform(cull,b"instances"),count)
                groups = (count+63)//64
                if groups:
                    g["glDispatchCompute"](groups,1,1)
                error("Visibility dispatch")

            def compaction():
                g["glUseProgram"](compact)
                g["glUniform1ui"](uniform(compact,b"instances"),count)
                g["glUniform1ui"](uniform(compact,b"vertices"),len(mesh))
                g["glDispatchCompute"](1,1,1)
                error("Compaction dispatch")

            def rasterize():

                g["glGenVertexArrays"](1,C.byref(vao))
                g["glBindVertexArray"](vao)
                buffer(ARRAY,buffers[4],C.sizeof(mesh_data),mesh_data)
                g["glEnableVertexAttribArray"](0)
                g["glVertexAttribPointer"](0,3,0x1406,0,0,None)
                if using_meshlets:
                    uid=(U*max(count,1))(*range(count))
                    buffer(ARRAY,buffers[nb-1],C.sizeof(uid),uid)
                    g["glEnableVertexAttribArray"](1)
                    g["glVertexAttribIPointer"](1,1,0x1405,4,None)
                    g["glVertexAttribDivisor"](1,1)
                    element=(U*len(packed["indices"]))(*packed["indices"])
                    buffer(0x8893,buffers[nb-2],C.sizeof(element),element)
                    words=(U*max(5,len(records)*5))(*(i for r in records for i in r))
                    buffer(INDIRECT,buffers[nb-3],C.sizeof(words),words)

                g["glGenFramebuffers"](1,C.byref(fb))
                g["glBindFramebuffer"](0x8D40,fb)
                g["glGenRenderbuffers"](nrb,rb)
                for handle, fmt, attachment in zip(rb if not deferred else rb[:2],
                                                    (0x8236,0x81A6,0x881A),(0x8CE0,0x8D00,0x8CE1)):
                    g["glBindRenderbuffer"](0x8D41,handle)
                    g["glRenderbufferStorage"](0x8D41,fmt,width,height)
                    g["glFramebufferRenderbuffer"](0x8D40,attachment,0x8D41,handle)
                if deferred:
                    g["glGenTextures"](2,gbuffers)
                    for n,t in enumerate(gbuffers):
                        g["glActiveTexture"](0x84C0+n)
                        g["glBindTexture"](0x0DE1,t)
                        g["glTexStorage2D"](0x0DE1,1,0x8814,width,height)
                        g["glTexParameteri"](0x0DE1,0x2801,0x2600)
                        g["glTexParameteri"](0x0DE1,0x2800,0x2600)
                        g["glFramebufferTexture2D"](0x8D40,0x8CE1+n,0x0DE1,t,0)
                    g["glDrawBuffers"](3,(U*3)(0x8CE0,0x8CE1,0x8CE2))
                elif material is not None:
                    g["glDrawBuffers"](2,(U*2)(0x8CE0,0x8CE1))
                _need(g["glCheckFramebufferStatus"](0x8D40)==0x8CD5,"Incomplete object ID/depth target.")
                g["glViewport"](0,0,width,height)
                g["glClearBufferuiv"](0x1800,0,(U*4)(0,0,0,0))
                if material is not None:
                    g["glClearBufferfv"](0x1800,1,(F*4)(0,0,0,0))
                if deferred:
                    g["glClearBufferfv"](0x1800,2,(F*4)(0,0,0,0))
                g["glClearBufferfv"](0x1801,0,(F*1)(1))
                g["glEnable"](0x0B71)
                g["glUseProgram"](draw)
                g["glUniformMatrix4fv"](uniform(draw,b"camera"),1,0,matrix_data)
                if material is not None and not deferred:
                    material_uniforms(draw)
                if texture is not None:
                    texture_uniforms(draw,True)
                if clustered:
                    g["glUniform3i"](uniform(draw,b"grid"),*clusters["grid"])
                    g["glUniform2f"](uniform(draw,b"viewport_size"),width,height)
                    g["glUniform2f"](uniform(draw,b"frustum"),*frustum)

                if using_meshlets:
                    g["glBindBuffer"](INDIRECT,buffers[nb-3])
                    if records:
                        g["glMultiDrawElementsIndirect"](0x0004,0x1405,None,len(records),0)
                else:
                    g["glBindBuffer"](INDIRECT,buffers[3])
                    g["glDrawArraysIndirect"](0x0004,None)
                error("Indirect draw")

            def illuminate():
                g["glGenFramebuffers"](1,C.byref(lighting_fb))
                g["glBindFramebuffer"](0x8D40,lighting_fb)
                g["glBindRenderbuffer"](0x8D41,rb[2])
                g["glRenderbufferStorage"](0x8D41,0x881A,width,height)
                g["glFramebufferRenderbuffer"](0x8D40,0x8CE0,0x8D41,rb[2])
                _need(g["glCheckFramebufferStatus"](0x8D40)==0x8CD5,"Incomplete deferred color target.")
                g["glDisable"](0x0B71)
                g["glUseProgram"](lighting)
                material_uniforms(lighting)
                if texture is not None:
                    texture_uniforms(lighting,False)
                for n,name in enumerate((b"location_buffer",b"normal_buffer")):
                    g["glActiveTexture"](0x84C0+n)
                    g["glBindTexture"](0x0DE1,gbuffers[n])
                    g["glUniform1i"](uniform(lighting,name),n)
                g["glDrawArrays"](0x0004,0,3)
                error("Deferred lighting")

            def inspect():
                g["glBindFramebuffer"](0x8CA8,fb)
                g["glReadPixels"](0,0,width,height,0x8D94,0x1405,pixels)
                if read_depth:
                    g["glReadPixels"](0,0,width,height,0x1902,0x1406,depth_pixels)
                if read_normals:
                    g["glReadBuffer"](0x8CE2)
                    g["glReadPixels"](0,0,width,height,0x1908,0x1406,normal_pixels)


                if material is not None:
                    if deferred:
                        g["glBindFramebuffer"](0x8CA8,lighting_fb)
                    g["glReadBuffer"](0x8CE0 if deferred else 0x8CE1)
                    g["glReadPixels"](0,0,width,height,0x1908,0x140B,hdr_pixels)

                if using_meshlets:
                    cmd[0],cmd[1]=len(packed["indices"]),len(selected)
                    ids.extend(selected)
                    error("Multi-draw readback")
                    return
                # Diagnostic readback only after consumption: the CPU never writes this draw command.
                g["glGetBufferSubData"](INDIRECT,0,16,cmd)
                _need(cmd[1] <= count, "Visibility result exceeded input count.")
                read_ids = (U*cmd[1])()
                if read_ids:
                    g["glBindBuffer"](SSBO, buffers[2])
                    g["glGetBufferSubData"](SSBO,0,C.sizeof(read_ids),read_ids)
                ids.extend(read_ids)
                error("Visibility readback")

            pixels, cmd, ids = (U*(width*height))(), (U*4)(), []
            hdr_pixels = (C.c_uint16*(width*height*4))() if material is not None else None
            depth_pixels = (F*(width*height))() if read_depth else None
            normal_pixels = (F*(width*height*4))() if read_normals else None
            gpu_passes = (
                Pass("visibility", (("bounds","shader"),), (("marks","shader"),)),
                Pass("compact", (("marks","shader"),),
                     (("visible","shader"),("command","shader"))),
            )
            commands=(("meshlet_commands","indirect"),) if using_meshlets else (
                      ("visible","shader"),("command","indirect"))
            diag=() if using_meshlets else (("command","readback"),("visible","readback"))
            graph = compile_schedule((
                *gpu_passes,
                Pass("draw", commands+(("mesh","vertex"),),
                     (("target","ordered"),("gbuffer","ordered")) if deferred else (("target","ordered"),)),
                *((Pass("lighting", (("gbuffer","texture"),), (("lit","ordered"),)),) if deferred else ()),
                Pass("inspect", (("target","readback"),)+diag+((("lit","readback"),) if deferred else ()),
                     (("diagnostics","ordered"),)),
            ), ("bounds","mesh","meshlet_commands"), ("diagnostics",))
            execute(graph, {"visibility":visibility,"compact":compaction,"draw":rasterize,
                            "inspect":inspect,"lighting":illuminate}, g["glMemoryBarrier"])
            result = {"backend":backend,"command":list(cmd),"visible":ids,
                    "passes":[{"name":n,"barrier":b} for n,b in graph],
                    "size":[width,height],"rows":"bottom-up",
                    "object_ids_le":struct.pack(f"<{len(pixels)}I",*pixels)}
            if using_meshlets:
                from mossrail_document import encode, sha
                result["meshlet_draw"]={"submission":"GL glMultiDrawElementsIndirect",
                    "transfer":"compute buffer readback and upload across local EGL contexts",
                    "backend":selection["backend"],"record_fields":selection["fields"],
                    "record_sha256":sha(encode(records)),"records":len(records),
                    "visible_records":sum(1 for r in records if r[0]),"indices_submitted":sum(r[0] for r in records),
                    "meshlets":len(packed["meshlets"]),"shared_vertices":len(packed["vertices"])}
            if hdr_pixels is not None:
                result["rgba16f_le"] = struct.pack(f"<{len(hdr_pixels)}H", *hdr_pixels)
            if clustered:
                from mossrail_document import encode, sha
                result["forward_plus"] = {"compute":clusters["compute"],"stats":clusters["stats"],
                                          "grid":clusters["grid"],
                                          "light_csr_sha256":sha(encode([clusters["light_ids"],clusters["offsets"],
                                                                        clusters["light_indices"]]))}
            if depth_pixels is not None:
                result["depth"] = list(depth_pixels)
            if normal_pixels is not None:
                result["normals_f32_le"] = struct.pack(f"<{len(normal_pixels)}f",*normal_pixels)
            return result
        finally:
            g["glDeleteBuffers"](nb,buffers)
            g["glDeleteRenderbuffers"](nrb,rb)
            g["glDeleteFramebuffers"](1,C.byref(fb))
            g["glDeleteFramebuffers"](1,C.byref(lighting_fb))
            g["glDeleteTextures"](2,gbuffers)
            g["glDeleteTextures"](1,C.byref(tex_handle))
            g["glDeleteTextures"](1,C.byref(table_handle))
            g["glDeleteVertexArrays"](1,C.byref(vao))
            for p in programs: g["glDeleteProgram"](p)
            for s in shaders: g["glDeleteShader"](s)


def render_frame(vertices, instances, camera, eye, max_distance, size, material=None,
                 mode="forward", occluders=None, forward_plus=None, texture=None,
                 *, read_depth=False, read_normals=False, meshlet_gpu=None, diffuse_only=False):
    """Use same-frame opaque GL depth as conservative CPU HZB input."""
    if occluders is None:
        return render_visibility(vertices,instances,camera,eye,max_distance,size,material,mode,
                                 forward_plus=forward_plus,texture=texture,read_depth=read_depth,
                                 read_normals=read_normals,meshlet_gpu=meshlet_gpu,diffuse_only=diffuse_only)
    from mossrail_render3d_occlusion import select
    _need(type(instances) in (list,tuple) and type(occluders) is list and
          1 <= len(occluders) <= len(instances) and
          all(type(i) is int and 0 <= i < len(instances) for i in occluders) and
          len(set(occluders))==len(occluders), "Invalid opaque occluder selection.")
    prepass = render_visibility(vertices,instances,camera,eye,max_distance,size,
                                material=material if texture is not None else None,
                                allowed=occluders,read_depth=True,texture=texture)
    definite = set(occluders)
    lo = [min(v[k] for v in vertices) for k in range(3)]
    hi = [max(v[k] for v in vertices) for k in range(3)]
    boxes = [{"id":str(i),"min":[a[k]+lo[k] for k in range(3)],
              "max":[a[k]+hi[k] for k in range(3)]}
             for i,a in enumerate(instances) if i not in definite]
    decision = select(prepass["depth"],*size,camera,boxes,
                      depth_camera=camera,depth_frame=0,frame=0,epsilon=.0002)
    hidden = [int(j) for j in decision["occluded"]]
    result = render_visibility(vertices,instances,camera,eye,max_distance,size,material,mode,
                               allowed=set(range(len(instances)))-set(hidden),forward_plus=forward_plus,texture=texture,
                               read_depth=read_depth,read_normals=read_normals,meshlet_gpu=meshlet_gpu,
                               diffuse_only=diffuse_only)
    result["occlusion"] = {"domain":"same-frame Mesa depth → CPU conservative HZB",
                           "opaque_ids":occluders,"culled_ids":hidden,"levels":decision["levels"],
                           "prepass_indirect":prepass["command"]}
    return result


def frame_job(workspace, job, *, read_depth=False, read_normals=False):
    """Load an existing Mossrail maquette, then return the actual offscreen buffers."""
    from mossrail_document import decode, encode, sha

    common = {"schema","instances","camera","eye","max_distance","size"}
    optional = {"material","mode","occluders","meshlets","lod","forward_plus","texture_page","virtual_texture","subsurface"}
    _need(type(job) is dict and job.get("schema")=="mossrail.render3d.visibility/v1",
          "Invalid visibility job schema.")
    sources={"mesh_stream","maquette","terrain","animation","virtual_geometry"} & job.keys()
    _need(len(sources)==1, "Choose exactly one geometry source.")
    source_kind=next(iter(sources))
    streamed=source_kind=="mesh_stream"
    required = common | ({source_kind,"mesh"} if source_kind=="maquette" else {source_kind})
    _need(required <= job.keys() <= required | optional and (source_kind=="maquette" or "lod" not in job),
          "Invalid visibility job fields.")
    source_report=None
    if source_kind=="virtual_geometry":
        from mossrail_render3d_virtual_job import materialize
        meshes,source_pin,source_report=materialize(workspace,job,_floats,_need)
        document={"meshes":meshes}
        index=0
    elif streamed:
        from mossrail_render3d_mesh_stream import run as stream_mesh
        request=job["mesh_stream"]
        _need(type(request) is dict and request.keys()=={"plan","mesh_id"} and
              type(request["mesh_id"]) is str, "Invalid mesh stream binding.")
        source=workspace.read(request["plan"])[0]
        source_pin=sha(source)
        stream, steps=stream_mesh(workspace,decode(source))
        page=stream.geometry(request["mesh_id"])
        _need(page is not None,"The requested mesh is not resident after the final stream step.")
        document={"meshes":[page]}
        index=0
    elif source_kind=="terrain":
        from asset_inventory import InventoryError
        from mossrail_terrain3d import materialize
        source=workspace.read(job["terrain"],64*1024)[0]
        source_pin=sha(source)
        try:
            document, source_report=materialize(decode(source))
        except InventoryError as exc:
            fail(exc.code,str(exc))
        index=0
    elif source_kind=="animation":
        from mossrail_anim3d_flow import run as animate
        desc=job["animation"]
        _need(type(desc) is dict and desc.keys()=={"plan","frame"} and
              type(desc["frame"]) is int and 0<=desc["frame"]<120, "Invalid animation frame request.")
        source=workspace.read(desc["plan"],512*1024)[0]
        source_pin=sha(source)
        anim_plan=decode(source)
        animation=animate(workspace,workspace.engine,desc["plan"])
        _need(animation["source_sha256"]==source_pin, "Animation plan changed during sampling.")
        n=desc["frame"]
        _need(n<len(animation["frames"]) and bool(animation["validation"].get("native_skin")),
              "Animation does not contain a skinned frame at that tick.")
        frame=animation["frames"][n]
        triangles=anim_plan["mesh"]["triangles"]
        document={"meshes":[{"vertices":frame["vertices"],"triangles":triangles}]}
        source_report={"frame":n,"morph_weights_ppm":frame.get("morph_weights",{}),
                       "native_skin":True,"vertices_sha256":sha(encode(frame["vertices"]))}
        index=0
    else:
        source=workspace.read(job["maquette"])[0]
        source_pin=sha(source)
        document=decode(source)
        _need(type(document) is dict and type(document.get("version")) is int and
              document["version"]==1 and type(document.get("meshes")) is list, "Invalid maquette.")
        index=job["mesh"]
        _need(type(index) is int and 0<=index<len(document["meshes"]), "Unknown maquette mesh.")
    selected = list(range(len(document["meshes"]))) if source_kind=="virtual_geometry" else [index]
    if "lod" in job:
        from mossrail_render3d_meshlets import select_meshes
        lod = job["lod"]
        _need(type(lod) is dict and lod.keys()=={"levels","focus","extent_tolerance"},
              "Invalid LOD selection.")
        eye, focus = _floats(job["eye"],3),_floats(lod["focus"],3)
        selection = select_meshes(document,lod["levels"],math.dist(eye,focus),
                                  extent_tolerance=lod["extent_tolerance"])
        selected = selection["parts"]
    else:
        selection = None
    meshlet_spec = job.get("meshlets")
    if source_kind=="virtual_geometry":
        if meshlet_spec is None:
            meshlet_spec={"max_vertices":64,"max_triangles":126,"gpu":True}
        else:
            _need(type(meshlet_spec) is dict and meshlet_spec.get("gpu") is True,
                  "Virtual geometry requires the indirect GPU meshlet path.")
    gpu_meshlets=None
    if meshlet_spec is not None:
        ml_keys={"max_vertices","max_triangles"}
        _need(type(meshlet_spec) is dict and ml_keys<=meshlet_spec.keys()<=ml_keys|{"gpu"} and
              type(meshlet_spec.get("gpu",False)) is bool,"Invalid meshlet settings.")
        if meshlet_spec.get("gpu"):
            gpu_meshlets={k:meshlet_spec[k] for k in ml_keys}
            meshlet_spec=None
        else:
            meshlet_spec={k:meshlet_spec[k] for k in ml_keys}
        from mossrail_render3d_meshlets import partition, flatten

    flat, counts = [], []
    for i in selected:
        mesh = document["meshes"][i]
        _need(type(mesh) is dict and type(mesh.get("vertices")) is list and
              3 <= len(mesh["vertices"]) <= 36000 and type(mesh.get("triangles")) is list and
              1 <= len(mesh["triangles"]) <= 12000, "Invalid maquette triangle list.")
        vertices, triangles = mesh["vertices"], mesh["triangles"]
        _need(all(type(f) is list and len(f) == 3 and all(type(i) is int and 0 <= i < len(vertices) for i in f)
                  for f in triangles), "Invalid maquette triangle index.")
        _need(len(flat)+3*len(triangles)<=36000,"Selected mesh parts exceed the triangle budget.")
        if meshlet_spec is None:
            flat.extend(vertices[j] for face in triangles for j in face)
        else:
            chunks = partition(vertices,triangles,**meshlet_spec)
            flat.extend(flatten(vertices,chunks,expected_triangles=len(triangles)))
            counts.append(len(chunks))
    _need(not ("texture_page" in job and "virtual_texture" in job),"Choose one material texture source.")
    virtual_report=None
    if "virtual_texture" in job:
        from mossrail_render3d_virtual_texture_job import prepare
        texture,virtual_report=prepare(workspace,job["virtual_texture"])
    elif "texture_page" in job:
        from mossrail_render3d_texture_stream import TextureStream
        desc=job["texture_page"]
        _need(type(desc) is dict and desc.keys()=={"manifest","budget_bytes","page","rect","cutoff"} and
              type(desc["page"]) is list and len(desc["page"])==3, "Invalid streamed texture binding.")
        tex_stream=TextureStream.from_manifest(workspace,desc["manifest"],desc["budget_bytes"])
        tex_page=tex_stream.load(*desc["page"])
        texture={"page":tex_page,"rect":desc["rect"],"cutoff":desc["cutoff"]}
    else:
        texture=None
    sss=job.get("subsurface")
    _need(sss is None or job.get("material") is not None,"Subsurface diffusion needs a lit material.")
    args=(flat,job["instances"],job["camera"],job["eye"],job["max_distance"],job["size"],
          job.get("material"),job.get("mode","forward"),job.get("occluders"),job.get("forward_plus"),texture)
    result=render_frame(*args,read_depth=read_depth or sss is not None,read_normals=read_normals,
                        meshlet_gpu=gpu_meshlets)
    if sss is not None:
        from mossrail_render3d_subsurface import resolve
        diffuse=render_frame(*args,meshlet_gpu=gpu_meshlets,diffuse_only=True)
        result=resolve(result,diffuse,sss)
        if not read_depth:
            result.pop("depth",None)
    if virtual_report is not None:
        result["virtual_texture"]=virtual_report
    elif texture is not None:
        result["texture_page"]={"pin":tex_page.source_sha256,"page":desc["page"],"stats":tex_stream.stats(),
                                "upload":"GL_SRGB8_ALPHA8 planar color with optional alpha cutout"}
    if selection is not None:
        result["lod"] = selection
    if meshlet_spec is not None:
        result["meshlets"] = {"mode":"CPU partition + exact expansion to the indirect vertex buffer",
                              "parts":selected,"counts":counts}
    if streamed:
        result["mesh_stream"]={"scope":"CPU pinned indexed geometry consumed by indirect drawing",
                               "mesh_id":request["mesh_id"],"steps":steps}
    if source_report is not None:
        result[source_kind]=source_report
    return result, source_pin, index


def run(workspace, job_path):
    """Produce an auditable receipt without embedding the full offscreen buffers."""
    from collections import Counter
    from mossrail_document import decode, sha

    raw = workspace.read(job_path)[0]
    job = decode(raw)
    result, source_pin, index = frame_job(workspace,job)
    pixels = result.pop("object_ids_le")
    result.pop("depth",None)
    result.pop("normals_f32_le",None)
    count = Counter(i for i, in struct.iter_unpack("<I",pixels))
    if "rgba16f_le" in result:
        hdr = result.pop("rgba16f_le")
        peak = [0.0,0.0,0.0]
        for r,g,b,a in struct.iter_unpack("<4e",hdr):
            _need(math.isfinite(r) and math.isfinite(g) and math.isfinite(b),
                  "Forward shading produced a nonfinite value.")
            peak = [max(peak[0],r),max(peak[1],g),max(peak[2],b)]
        result[job.get("mode","forward")] = {"format":"linear RGBA16F","sha256":sha(hdr),"peak_rgb":peak}

    key=next(f"{name}_sha256" for name in ("maquette","mesh_stream_plan","terrain","animation","virtual_geometry")
             if name in job or (name=="mesh_stream_plan" and "mesh_stream" in job))
    return {"schema":"mossrail.render3d.visibility.receipt/v1",
            "job_sha256":sha(raw),key:source_pin,"mesh":index,
            "object_ids_sha256":sha(pixels),"pixels":[[i,n] for i,n in sorted(count.items())],**result}
