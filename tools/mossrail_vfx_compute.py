"""Bounded particle integer integration by actual software GL compute (SSBO)."""
from mossrail_document import Fault, decode, encode
from mossrail_shader_compute import c,P,I,U,B,S,PI,PS,SSBO,bindings,egl_context,MAP_READ_BIT

KERNEL=b'''#version 430 core
layout(local_size_x=8) in;
layout(std430,binding=0) buffer Integrator { int values[]; };
uniform uint count_in;
void main(){
 uint row=gl_GlobalInvocationID.x;
 if(row>=count_in) return;
 uint base=row*9u;
 for(uint axis=0u;axis<3u;++axis){
   uint j=base+axis;
   int v=values[j+3u]+values[j+6u];
   values[j+3u]=v;
   values[j]+=v;
 }
}
'''

def need(ok,message):
    if not ok:
        raise Fault('MR_VFX_COMPUTE',message)

def step_gpu(rows):
    need(type(rows) is list and 1<=len(rows)<=128,'Expected 1–128 particles.')
    flat=[]
    for row in rows:
        need(type(row) is dict and row.keys()=={'pos','velocity','accel'},'Invalid particle fields.')
        for key in ('pos','velocity','accel'):
            v=row[key]
            need(type(v) is list and len(v)==3 and all(type(n) is int and -715827882<=n<=715827882 for n in v),
                 'Particle vector exceeds signed integration bounds.')
            flat.extend(v)
    count=len(rows)
    with egl_context('desktop') as (library,backend):
        pu=c.POINTER(U);size_t=c.c_ssize_t
        g=bindings(library,{
            'glGetError':(U,),'glCreateShader':(U,U),'glShaderSource':(None,U,I,PS,PI),'glCompileShader':(None,U),
            'glGetShaderiv':(None,U,U,PI),'glCreateProgram':(U,),'glAttachShader':(None,U,U),
            'glLinkProgram':(None,U),'glGetProgramiv':(None,U,U,PI),'glUseProgram':(None,U),
            'glGetUniformLocation':(I,U,S),'glUniform1ui':(None,I,U),'glGenBuffers':(None,I,pu),
            'glBindBuffer':(None,U,U),'glBufferData':(None,U,size_t,P,U),'glBindBufferBase':(None,U,U,U),
            'glDispatchCompute':(None,U,U,U),'glMemoryBarrier':(None,U),
            'glMapBufferRange':(P,U,size_t,size_t,U),'glUnmapBuffer':(B,U)})
        shader=g['glCreateShader'](0x91b9)
        need(shader,'Cannot allocate particle shader.')
        g['glShaderSource'](shader,1,c.byref(S(KERNEL)),c.byref(I(len(KERNEL))))
        g['glCompileShader'](shader)
        status=I()
        g['glGetShaderiv'](shader,0x8b81,c.byref(status))
        need(status.value==1,'Fixed particle kernel compile failed.')
        program=g['glCreateProgram']()
        g['glAttachShader'](program,shader);g['glLinkProgram'](program)
        g['glGetProgramiv'](program,0x8b82,c.byref(status))
        need(status.value==1,'Fixed particle link failed.')
        g['glUseProgram'](program)
        at=g['glGetUniformLocation'](program,b'count_in')
        need(at>=0,'Particle count uniform is unavailable.')
        g['glUniform1ui'](at,count)
        view=(c.c_int32*len(flat))(*flat);length=c.sizeof(view);buf=U()
        g['glGenBuffers'](1,c.byref(buf));g['glBindBuffer'](SSBO,buf)
        g['glBufferData'](SSBO,length,view,0x88ea);g['glBindBufferBase'](SSBO,0,buf)
        groups=(count+7)//8
        g['glDispatchCompute'](groups,1,1);g['glMemoryBarrier'](0x2000|0x0200)
        need(g['glGetError']()==0,'Compute dispatch failed.')
        ptr=g['glMapBufferRange'](SSBO,0,length,MAP_READ_BIT)
        need(ptr,'Computed storage readback unavailable.')
        result=list((c.c_int32*len(flat)).from_address(ptr))
        need(g['glUnmapBuffer'](SSBO) and g['glGetError']()==0,'Invalid computed storage readback.')
        return {'backend':backend,'dispatch_groups':groups,'pos_vel':[
            {'pos':result[k:k+3],'velocity':result[k+3:k+6]} for k in range(0,len(flat),9)]}

if __name__=='__main__':
    import sys
    try:
        sys.stdout.buffer.write(encode({'ok':True,'result':step_gpu(decode(sys.stdin.buffer.read(32768)))}))
    except Fault as e:
        sys.stdout.buffer.write(encode({'ok':False,'diagnostic':e.data}))
