"""Pack meshlet index spans and compute per-instance indirect records in Mesa."""

import ctypes as C
import math

from mossrail_document import fail
from mossrail_render3d_meshlets import coordinates, integer, num, partition
from mossrail_shader_compute import bindings, egl_context

U, I, F, P, S = C.c_uint32, C.c_int32, C.c_float, C.c_void_p, C.c_char_p
PU, PI, PF = C.POINTER(U), C.POINTER(I), C.POINTER(F)
SSBO = 0x90D2
MAX_PAIRS = 32768
SOURCE = b"""#version 430 core
layout(local_size_x=64) in;
layout(std430,binding=0) readonly buffer Spheres { vec4 sphere[]; };
layout(std430,binding=1) readonly buffer Spans { uvec2 span[]; };
layout(std430,binding=2) readonly buffer Translations { vec4 translation[]; };
layout(std430,binding=3) writeonly buffer Commands { uint out_word[]; };
uniform mat4 camera;
uniform vec3 eye;
uniform float distance_limit;
uniform uint meshlets;
uniform uint pair_count;
void main() {
    uint gid=gl_GlobalInvocationID.x;
    if(gid>=pair_count) return;
    uint instance=gid/meshlets, meshlet=gid%meshlets;
    vec4 b=sphere[meshlet];
    vec3 center=b.xyz+translation[instance].xyz;
    vec4 p=vec4(center,1.0);
    float d=distance(eye,center);
    bool visible=d<=distance_limit+b.w+2e-6*max(1.0,d);
    for(int axis=0;axis<3;++axis) {
        for(int sign=-1;sign<=1;sign+=2) {
            vec4 q=vec4(camera[0][3]+sign*camera[0][axis],camera[1][3]+sign*camera[1][axis],
                        camera[2][3]+sign*camera[2][axis],camera[3][3]+sign*camera[3][axis]);
            float radius=b.w*length(q.xyz);
            float slack=2e-6*max(1.0,dot(abs(q),abs(p))+radius);
            visible=visible && dot(q,p)>=-radius-slack;
        }
    }
    uint start=gid*5u;
    out_word[start]=visible ? span[meshlet].y : 0u;
    out_word[start+1u]=visible ? 1u : 0u;
    out_word[start+2u]=span[meshlet].x;
    out_word[start+3u]=0u;
    out_word[start+4u]=instance;
}
"""


def need(ok, message):
    if not ok:
        fail("MR_RENDER3D_MESHLET_DRAW", message)


def vector(value, size):
    need(type(value) in (tuple, list) and len(value) == size and
         all(num(x, -1e6, 1e6) for x in value), "Expected a bounded finite vector.")
    return tuple(value)


def pack(vertices, triangles, *, max_vertices=64, max_triangles=126):
    """Produce shared positions and U32 index data suitable for element-buffer upload."""
    meshlets = partition(vertices, triangles, max_vertices, max_triangles)
    words, spans = [], []
    for m in meshlets:
        rows = m["vertex_indices"]
        start = len(words)
        words.extend(rows[i] for t in m["triangles"] for i in t)
        spans.append({"first_index": start, "index_count": len(words)-start,
                      "center": m["center"], "radius": m["radius"], "source_triangles": m["source_triangles"]})
    return {"vertices": [list(v) for v in vertices], "indices": words, "meshlets": spans}


def validate(packed):
    need(type(packed) is dict and packed.keys() == {"vertices", "indices", "meshlets"}, "Invalid packed geometry.")
    vertices, words, spans = (packed[k] for k in ("vertices", "indices", "meshlets"))
    coordinates(vertices)
    need(type(words) is list and 3 <= len(words) <= 36000 and len(words)%3 == 0 and
         all(integer(x, 0, len(vertices)-1) for x in words) and
         type(spans) is list and 1 <= len(spans) <= len(words)//3, "Invalid index data or meshlet count.")
    start, checked, coverage = 0, [], set()
    for span in spans:
        need(type(span) is dict and span.keys() == {"first_index", "index_count", "center", "radius", "source_triangles"},
             "Invalid meshlet metadata.")
        first, count, center, radius, ids = (span[k] for k in ("first_index", "index_count", "center", "radius", "source_triangles"))
        center = vector(center, 3)
        need(type(first) is int and first == start and integer(count, 3, 126*3) and count%3 == 0 and start+count <= len(words)
             and num(radius, 0, 2e6) and type(ids) is list and len(ids) == count//3 and
             all(integer(i, 0, len(words)//3-1) for i in ids) and len(set(ids)) == len(ids) and not coverage.intersection(ids),
             "Overlapping, gapped or invalid meshlet index span.")
        used = set(words[start:start+count])
        need(len(used) <= 64 and all(math.dist(vector(vertices[i], 3), center) <= radius + 1e-10 for i in used),
             "Meshlet sphere must enclose its indexed positions.")
        checked.append((center, radius, first, count))
        coverage.update(ids)
        start += count
    need(start == len(words), "Meshlet spans do not cover the complete index data.")
    return checked


def select_gpu(packed, instances, camera, eye, max_distance):
    """Return ordered DrawElementsIndirect records and visible (instance, meshlet) pairs.

    All decisions run in Mesa compute, not CPU. This diagnostic reads the
    records back; a separate renderer may upload/use them but does not run here.
    Instances are translations only. Culled pairs retain their slot with count 0.
    """
    spans = validate(packed)
    camera, eye = vector(camera, 16), vector(eye, 3)
    need(num(max_distance, 1e-5, 1e6) and
         all(any(camera[col*4+3]+s*camera[col*4+i] for col in range(3)) for s in (-1,1) for i in range(3)),
         "Invalid camera frustum or distance limit.")
    need(type(instances) in (list, tuple) and 1 <= len(instances) <= 4096 and len(instances)*len(spans) <= MAX_PAIRS,
         "Meshlet/instance combinations exceed the compute budget.")
    instance_data = [vector(x, 3) for x in instances]
    n = len(spans)*len(instances)
    spheres = (F*(4*len(spans)))(*(v for center, radius, _, _ in spans for v in (*center,radius)))
    offsets = (U*(2*len(spans)))(*(v for _, _, start, count in spans for v in (start,count)))
    translations = (F*(4*len(instances)))(*(v for t in instance_data for v in (*t,0)))
    computed = (U*(5*n))()
    with egl_context("desktop") as (lib,backend):
        g = bindings(lib,{
            "glGetError":(U,), "glCreateShader":(U,U), "glShaderSource":(None,U,I,C.POINTER(S),PI),
            "glCompileShader":(None,U), "glGetShaderiv":(None,U,U,PI), "glDeleteShader":(None,U),
            "glCreateProgram":(U,), "glAttachShader":(None,U,U), "glLinkProgram":(None,U),
            "glGetProgramiv":(None,U,U,PI), "glUseProgram":(None,U), "glDeleteProgram":(None,U),
            "glGetUniformLocation":(I,U,S), "glUniform1ui":(None,I,U), "glUniform1f":(None,I,F),
            "glUniform3fv":(None,I,I,PF), "glUniformMatrix4fv":(None,I,I,C.c_ubyte,PF),
            "glGenBuffers":(None,I,PU), "glDeleteBuffers":(None,I,PU), "glBindBuffer":(None,U,U),
            "glBufferData":(None,U,C.c_ssize_t,P,U), "glBindBufferBase":(None,U,U,U),
            "glDispatchCompute":(None,U,U,U), "glMemoryBarrier":(None,U),
            "glGetBufferSubData":(None,U,C.c_ssize_t,C.c_ssize_t,P),
        })
        shader, prog, buffers = g["glCreateShader"](0x91B9), 0, (U*4)()
        need(bool(shader), "Could not allocate Mesa compute shader.")
        try:
            src, size, ok = S(SOURCE), I(len(SOURCE)), I()
            g["glShaderSource"](shader,1,C.byref(src),C.byref(size)); g["glCompileShader"](shader)
            g["glGetShaderiv"](shader,0x8B81,C.byref(ok)); need(bool(ok.value), "Meshlet compute shader failed compilation.")
            prog = g["glCreateProgram"](); need(bool(prog), "Could not allocate Mesa compute program.")
            g["glAttachShader"](prog,shader); g["glLinkProgram"](prog)
            g["glGetProgramiv"](prog,0x8B82,C.byref(ok)); need(bool(ok.value), "Meshlet compute program failed linking.")
            g["glUseProgram"](prog)
            def loc(name):
                j = g["glGetUniformLocation"](prog,name)
                need(j >= 0, "Missing meshlet compute uniform.")
                return j
            g["glUniformMatrix4fv"](loc(b"camera"),1,0,(F*16)(*camera))
            g["glUniform3fv"](loc(b"eye"),1,(F*3)(*eye))
            g["glUniform1f"](loc(b"distance_limit"),max_distance)
            g["glUniform1ui"](loc(b"meshlets"),len(spans)); g["glUniform1ui"](loc(b"pair_count"),n)
            g["glGenBuffers"](4,buffers)
            for i, data in enumerate((spheres, offsets, translations, computed)):
                g["glBindBuffer"](SSBO,buffers[i]); g["glBufferData"](SSBO,C.sizeof(data),None if i==3 else data,0x88E8)
                g["glBindBufferBase"](SSBO,i,buffers[i])
            g["glDispatchCompute"]((n+63)//64,1,1)
            g["glMemoryBarrier"](0x2000 | 0x0200 | 0x0040)
            g["glBindBuffer"](SSBO,buffers[3]); g["glGetBufferSubData"](SSBO,0,C.sizeof(computed),computed)
            need(g["glGetError"]()==0, "Mesa meshlet compute dispatch or readback failed.")
        finally:
            g["glDeleteBuffers"](4,buffers)
            if prog:
                g["glDeleteProgram"](prog)
            g["glDeleteShader"](shader)
    records, visible = [], []
    for i in range(n):
        row = list(computed[i*5:i*5+5]); instance, meshlet = divmod(i,len(spans))
        _, _, first, count = spans[meshlet]
        need(row[2:] == [first,0,instance] and tuple(row[:2]) in ((0,0),(count,1)), "Invalid device-generated draw record.")
        records.append(row)
        if row[0]:
            visible.append([instance,meshlet])
    return {"backend":backend,"records":records,"visible":visible,
            "fields":["count","instance_count","first_index","base_vertex","base_instance"]}
