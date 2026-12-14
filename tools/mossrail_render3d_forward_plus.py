"""Build conservative local-light lists for perspective Forward+ clusters."""

import math
import re

from mossrail_document import Fault

SCHEMA = "mossrail.forward-plus/v1"
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,47}\Z")
SCALE = 32
Q_LIMIT = 16_384
BLOCK = 16
WORDS = 4
MAX_LIGHTS = WORDS * 32
MAX_CLUSTERS = 1024
MAX_PAIRS = 32768

# One invocation owns the four uint words for a cluster, so no atomics or
# scheduling-dependent result order are necessary. Max |axis delta| is 32768;
# three squares together fit in uint32.
KERNEL = b"""#version 430 core
layout(local_size_x=16) in;
layout(std430,binding=0) readonly buffer Boxes { ivec4 bounds[]; };
layout(std430,binding=1) readonly buffer Lights { ivec4 lights[]; };
layout(std430,binding=2) writeonly buffer Visible { uvec4 masks[]; };
uniform uint cluster_count, light_count;
void main(){
    uint index=gl_GlobalInvocationID.x;
    if(index>=cluster_count) return;
    ivec3 minimum=bounds[index*2u].xyz, maximum=bounds[index*2u+1u].xyz;
    uvec4 flags=uvec4(0u);
    for(uint i=0u;i<light_count;++i){
        ivec4 light=lights[i];
        uvec3 d=uvec3(max(max(minimum-light.xyz,light.xyz-maximum),ivec3(0)));
        uint squared=d.x*d.x+d.y*d.y+d.z*d.z;
        uint r=uint(light.w);
        if(squared<=r*r) flags[i>>5u] |= 1u << (i&31u);
    }
    masks[index]=flags;
}
"""


def need(ok, message, code="MR_RENDER3D_FORWARD_PLUS"):
    if not ok:
        raise Fault(code, message)


def number(x, lo, hi):
    return type(x) in (int, float) and lo <= x <= hi


def axis_bounds(lo, hi, near, far, spread):
    values = [edge*depth*spread for edge in (lo, hi) for depth in (near, far)]
    return math.floor(min(values)*SCALE), math.ceil(max(values)*SCALE)


def cluster_boxes(camera, grid):
    nx, ny, nz = grid
    near, far = camera["near"], camera["far"]
    sy = math.tan(math.radians(camera["fov_y"])*.5)
    sx = sy * camera["aspect"]
    out = []
    for z in range(nz):
        lo = near + (far-near)*z/nz
        hi = near + (far-near)*(z+1)/nz
        for y in range(ny):
            ay, by = axis_bounds(1-2*(y+1)/ny, 1-2*y/ny, lo, hi, sy)
            for x in range(nx):
                ax, bx = axis_bounds(2*x/nx-1, 2*(x+1)/nx-1, lo, hi, sx)
                p, q = (ax, ay, math.floor(lo*SCALE)), (bx, by, math.ceil(hi*SCALE))
                need(all(-Q_LIMIT <= n <= Q_LIMIT for n in (*p,*q)),
                     "Projected cluster exceeds the fixed-point view bounds.")
                out.append(((x,y,z), p, q))
    return out


def prepare(camera, grid, lights):
    need(type(camera) is dict and camera.keys() == {"near","far","fov_y","aspect"}
         and number(camera["near"], .001, 128) and number(camera["far"], .001, 128)
         and camera["near"] < camera["far"] and number(camera["fov_y"], 5, 130)
         and number(camera["aspect"], .25, 4), "Invalid bounded perspective frustum.")
    need(type(grid) in (list, tuple) and len(grid) == 3 and
         all(type(n) is int and 1 <= n <= cap for n,cap in zip(grid,(32,32,16)))
         and math.prod(grid) <= MAX_CLUSTERS, "Invalid Forward+ cluster grid.")
    need(type(lights) is list and len(lights) <= MAX_LIGHTS and
         math.prod(grid)*len(lights) <= MAX_PAIRS, "Local-light cluster work exceeds bounds.")
    spheres = {}
    for row in lights:
        need(type(row) is dict and row.keys() == {"id","position","radius"} and
             type(row["id"]) is str and ID.fullmatch(row["id"]) and row["id"] not in spheres,
             "Invalid or repeated local light identifier.")
        p, r = row["position"], row["radius"]
        need(type(p) in (list,tuple) and len(p) == 3 and
             all(number(n,-Q_LIMIT/SCALE,Q_LIMIT/SCALE) for n in p)
             and number(r,0,(Q_LIMIT-1)/SCALE) and r>0, "Invalid local-light sphere.")
        # Rounding moves the center by at most sqrt(3)/2 grid units. The extra
        # unit in the radius covers this error instead of dropping edge lights.
        spheres[row["id"]] = (*[round(n*SCALE) for n in p], math.ceil(r*SCALE)+1)
    return cluster_boxes(camera, grid), sorted(spheres.items())


def _oracle(boxes, ordered):
    masks = []
    for _, lo, hi in boxes:
        flags = [0] * WORDS
        for index, (_, sphere) in enumerate(ordered):
            closest = [min(max(x, a), b) for x,a,b in zip(sphere[:3],lo,hi)]
            squared = sum((x-y)**2 for x,y in zip(sphere[:3],closest))
            if squared <= sphere[3]**2:
                flags[index//32] |= 1 << (index%32)
        masks.extend(flags)
    return masks


def _gpu(boxes, ordered):
    from mossrail_shader_compute import B, I, P, PI, PS, S, SSBO, U, bindings, c, egl_context

    packed_boxes = [n for _, a,b in boxes for p in (a,b) for n in (*p,0)]
    packed_lights = [n for _, sphere in ordered for n in sphere] or [0]*4
    count = len(boxes)
    with egl_context("desktop") as (library, backend):
        size_t = c.c_ssize_t
        g = bindings(library, {
            "glGetError": (U,), "glCreateShader": (U,U), "glShaderSource": (None,U,I,PS,PI),
            "glCompileShader": (None,U), "glGetShaderiv": (None,U,U,PI),
            "glCreateProgram": (U,), "glAttachShader": (None,U,U), "glLinkProgram": (None,U),
            "glGetProgramiv": (None,U,U,PI), "glUseProgram": (None,U),
            "glGetUniformLocation": (I,U,S), "glUniform1ui": (None,I,U),
            "glGenBuffers": (None,I,c.POINTER(U)), "glBindBuffer": (None,U,U),
            "glBufferData": (None,U,size_t,P,U), "glBindBufferBase": (None,U,U,U),
            "glDispatchCompute": (None,U,U,U), "glMemoryBarrier": (None,U),
            "glMapBufferRange": (P,U,size_t,size_t,U), "glUnmapBuffer": (B,U),
        })
        code = "MR_RENDER3D_FORWARD_PLUS_GPU"
        shader = g["glCreateShader"](0x91b9)
        need(shader, "Cannot allocate Forward+ compute shader.", code)
        g["glShaderSource"](shader, 1, c.byref(S(KERNEL)), c.byref(I(len(KERNEL))))
        g["glCompileShader"](shader)
        status = I()
        g["glGetShaderiv"](shader, 0x8b81, c.byref(status))
        need(status.value, "Forward+ compute shader compile failed.", code)
        program = g["glCreateProgram"]()
        g["glAttachShader"](program,shader)
        g["glLinkProgram"](program)
        g["glGetProgramiv"](program,0x8b82,c.byref(status))
        need(status.value, "Forward+ compute program link failed.", code)
        g["glUseProgram"](program)
        for name, value in ((b"cluster_count",count),(b"light_count",len(ordered))):
            uniform = g["glGetUniformLocation"](program,name)
            need(uniform >= 0,"Missing Forward+ compute uniform.",code)
            g["glUniform1ui"](uniform, value)
        buffers = (U*3)()
        g["glGenBuffers"](3,buffers)
        for slot, values in enumerate((packed_boxes, packed_lights, None)):
            data = (c.c_int32*len(values))(*values) if values is not None else None
            size = c.sizeof(data) if data is not None else count*WORDS*4
            g["glBindBuffer"](SSBO,buffers[slot])
            g["glBufferData"](SSBO,size,data,0x88ea)
            g["glBindBufferBase"](SSBO,slot,buffers[slot])
        groups = (count+BLOCK-1)//BLOCK
        g["glDispatchCompute"](groups,1,1)
        g["glMemoryBarrier"](0x2000|0x0200)
        need(g["glGetError"]()==0,"Forward+ compute dispatch failed.",code)
        g["glBindBuffer"](SSBO,buffers[2])
        ptr = g["glMapBufferRange"](SSBO,0,count*WORDS*4,1)
        need(ptr,"Forward+ compute storage readback failed.",code)
        visible = list((c.c_uint32*(count*WORDS)).from_address(ptr))
        need(g["glUnmapBuffer"](SSBO) and g["glGetError"]()==0,"Invalid Forward+ compute readback.",code)
    return visible, {"backend": backend, "dispatch_groups": groups, "verified": True}


def build(camera, grid, lights, gpu=False):
    """Positive +Z view space; row-major tiles from upper left, then depth."""
    need(type(gpu) is bool, "Expected an explicit Boolean GPU proof flag.")
    boxes, ordered = prepare(camera, grid, lights)
    expected = _oracle(boxes, ordered)
    proof = None
    masks = expected
    if gpu:
        masks, proof = _gpu(boxes, ordered)
        need(masks==expected, "GPU cluster masks differ from the CPU oracle.",
             "MR_RENDER3D_FORWARD_PLUS_GPU")
    ids = [name for name,_ in ordered]
    clusters = []
    offset, compact = [0], []
    for i, (tile,lo,hi) in enumerate(boxes):
        words = masks[i*WORDS:(i+1)*WORDS]
        indices = [j for j in range(len(ids)) if words[j//32] & (1 << (j%32))]
        clusters.append({"index":i,"tile":list(tile),"min_q":list(lo),"max_q":list(hi),
                         "lights":[ids[j] for j in indices]})
        compact.extend(indices)
        offset.append(len(compact))
    pairs = len(boxes)*len(ids)
    return {"schema":SCHEMA,"grid":list(grid),"view_scale":SCALE,
            "bounds":"conservative-subfrustum-aabb","light_ids":ids,"clusters":clusters,
            "offsets":offset,"light_indices":compact,"compute":proof,
            "stats":{"clusters":len(boxes),"lights":len(ids),"tested_pairs":pairs,
                     "assigned_pairs":len(compact),"culled_pairs":pairs-len(compact)}}


forward_plus = build
