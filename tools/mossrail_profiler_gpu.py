"""Real desktop GL timers on software Mesa, not hardware GPU telemetry."""
import ctypes as c
from time import perf_counter_ns
from mossrail_document import Fault, encode
from mossrail_shader_compute import egl_context,bindings,I,U,P,S,PI,PS

TIMER=0x88BF
SSBO=0x90D2
SOURCE=b'''#version 430 core
layout(local_size_x=64) in;
layout(std430,binding=0) buffer Buf { uint words[]; };
void main(){uint i=gl_GlobalInvocationID.x;words[i]=words[i]+i+1u;}
'''

def need(ok,msg):
    if not ok:
        raise Fault('MR_PROFILE_GL_TIMER',msg)

def measure():
    with egl_context('desktop') as (library,backend):
        pu=c.POINTER(U);q=c.c_uint64
        g=bindings(library,{
            'glGetError':(U,), 'glCreateShader':(U,U), 'glShaderSource':(None,U,I,PS,PI),
            'glCompileShader':(None,U),'glGetShaderiv':(None,U,U,PI),'glCreateProgram':(U,),
            'glAttachShader':(None,U,U),'glLinkProgram':(None,U),'glGetProgramiv':(None,U,U,PI),
            'glUseProgram':(None,U),'glGenBuffers':(None,I,pu),'glBindBuffer':(None,U,U),
            'glBufferData':(None,U,c.c_ssize_t,P,U),'glBindBufferBase':(None,U,U,U),
            'glGetBufferSubData':(None,U,c.c_ssize_t,c.c_ssize_t,P),'glDispatchCompute':(None,U,U,U),
            'glMemoryBarrier':(None,U),'glGetQueryiv':(None,U,U,PI),'glGenQueries':(None,I,pu),
            'glBeginQuery':(None,U,U),'glEndQuery':(None,U),'glGetQueryObjectui64v':(None,U,U,c.POINTER(q)),
            'glFinish':(None,)})
        status=I()
        g['glGetQueryiv'](TIMER,0x8864,c.byref(status))
        need(status.value>0,'GL_TIME_ELAPSED counter unavailable.')
        bits=status.value
        shader=g['glCreateShader'](0x91b9)
        g['glShaderSource'](shader,1,c.byref(S(SOURCE)),c.byref(I(len(SOURCE))))
        g['glCompileShader'](shader)
        g['glGetShaderiv'](shader,0x8b81,c.byref(status))
        need(status.value==1,'Timer shader failed to compile.')
        program=g['glCreateProgram']()
        g['glAttachShader'](program,shader)
        g['glLinkProgram'](program)
        g['glGetProgramiv'](program,0x8b82,c.byref(status))
        need(status.value==1,'Timer shader failed to link.')
        g['glUseProgram'](program)
        buf,query=U(),U()
        values=(U*2048)();size=c.sizeof(values)
        g['glGenBuffers'](1,c.byref(buf))
        g['glBindBuffer'](SSBO,buf)
        g['glBufferData'](SSBO,size,values,0x88ea)
        g['glBindBufferBase'](SSBO,0,buf)
        g['glGenQueries'](1,c.byref(query))
        def dispatch():
            g['glDispatchCompute'](32,1,1)
            g['glMemoryBarrier'](0x2000|0x0200)
        dispatch()
        g['glFinish']()
        need(g['glGetError']()==0,'Timer warm-up failed.')
        elapsed=[];host=[]
        for _ in range(7):
            result=q();start=perf_counter_ns()
            g['glBeginQuery'](TIMER,query)
            for _ in range(8):
                dispatch()
            g['glEndQuery'](TIMER)
            g['glGetQueryObjectui64v'](query,0x8866,c.byref(result))
            host.append(perf_counter_ns()-start)
            need(g['glGetError']()==0,'Timer query failed.')
            elapsed.append(result.value)
        g['glGetBufferSubData'](SSBO,0,size,values)
        need(g['glGetError']()==0 and all(v==(j+1)*57 for j,v in enumerate(values)),'Timer workload readback failed.')
        return {'backend':backend,'clock':'GL_TIME_ELAPSED','counter_bits':bits,'elapsed_ns':elapsed,
                'host_submit_and_wait_ns':host,'dispatches_per_sample':8,'words_per_dispatch':2048,
                'workload_verified':True,'hardware_gpu_ns':None,'vram_bytes':None,'draw_triangles':None}

if __name__=='__main__':
    import sys
    try:
        sys.stdout.buffer.write(encode({'ok':True,'result':measure()}))
    except Fault as e:
        sys.stdout.buffer.write(encode({'ok':False,'diagnostic':e.data}))
