"""Compile, draw and read diagnostic RGBA8 pixels in a Mesa worker."""
import ctypes as c
from mossrail_document import fail
from mossrail_shader_compute import egl_context, bindings

P,I,U,S,F,B=c.c_void_p,c.c_int,c.c_uint,c.c_char_p,c.c_float,c.c_ubyte
PI,PU,PS=c.POINTER(I),c.POINTER(U),c.POINTER(S)

def need(ok, code, message, **details):
    if not ok:
        fail(code,message,**details)

def render(sources,target,tint,texel):
    """Draw a full-screen triangle into an explicit RGBA8 framebuffer."""
    with egl_context(target) as (lib,backend):
        gl=bindings(lib,{
            'glCreateShader':(U,U),'glShaderSource':(None,U,I,PS,PI),
            'glCompileShader':(None,U),'glGetShaderiv':(None,U,U,PI),
            'glGetShaderInfoLog':(None,U,I,PI,P),'glCreateProgram':(U,),
            'glAttachShader':(None,U,U),'glLinkProgram':(None,U),
            'glGetProgramiv':(None,U,U,PI),'glGetProgramInfoLog':(None,U,I,PI,P),
            'glUseProgram':(None,U),'glGetUniformBlockIndex':(U,U,S),
            'glGetActiveUniformBlockiv':(None,U,U,U,PI),
            'glGenBuffers':(None,I,PU),'glBindBuffer':(None,U,U),
            'glBufferData':(None,U,c.c_ssize_t,P,U),'glUniformBlockBinding':(None,U,U,U),
            'glBindBufferBase':(None,U,U,U),'glGetUniformLocation':(I,U,S),'glUniform1i':(None,I,I),
            'glGenTextures':(None,I,PU),'glActiveTexture':(None,U),'glBindTexture':(None,U,U),
            'glTexParameteri':(None,U,U,I),'glTexImage2D':(None,U,I,I,I,I,I,U,U,P),
            'glGenFramebuffers':(None,I,PU),'glBindFramebuffer':(None,U,U),
            'glFramebufferTexture2D':(None,U,U,U,U,I),'glCheckFramebufferStatus':(U,U),
            'glGenVertexArrays':(None,I,PU),'glBindVertexArray':(None,U),
            'glViewport':(None,I,I,I,I),'glDisable':(None,U),
            'glDrawArrays':(None,U,I,I),'glReadPixels':(None,I,I,I,I,U,U,P),'glGetError':(U,)
        })
        def check(obj,kind,status,code,label):
            ok=I()
            gl['glGet'+kind+'iv'](obj,status,c.byref(ok))
            if not ok.value:
                log=c.create_string_buffer(2048)
                gl['glGet'+kind+'InfoLog'](obj,len(log),None,log)
                fail(code,label,log=log.value.decode('utf-8',errors='replace'))
        program=gl['glCreateProgram']()
        need(program,'MR_SHADER_PREVIEW','Cannot create local preview program.')
        for stage,token in [('vertex',0x8b31),('fragment',0x8b30)]:
            shader=gl['glCreateShader'](token)
            need(shader,'MR_SHADER_PREVIEW','Cannot allocate preview shader.')
            raw=sources[stage].encode('utf-8')
            need(len(raw)<=32768,'MR_SHADER_GRAPH','Generated stage is too large.')
            gl['glShaderSource'](shader,1,c.byref(S(raw)),c.byref(I(len(raw))))
            gl['glCompileShader'](shader)
            check(shader,'Shader',0x8b81,'MR_SHADER_COMPILE',f'{stage} shader compile failed.')
            gl['glAttachShader'](program,shader)
        gl['glLinkProgram'](program)
        check(program,'Program',0x8b82,'MR_SHADER_LINK','Shader preview did not link.')
        gl['glUseProgram'](program)
        ubo=gl['glGetUniformBlockIndex'](program,b'Material')
        slot=gl['glGetUniformLocation'](program,b'tex')
        if ubo!=0xffffffff:
            size=I()
            gl['glGetActiveUniformBlockiv'](program,ubo,0x8a40,c.byref(size))
            need(size.value==16,'MR_SHADER_PREVIEW','Unexpected Material uniform block size.')
            buf=U()
            gl['glGenBuffers'](1,c.byref(buf))
            gl['glBindBuffer'](0x8a11,buf)
            gl['glBufferData'](0x8a11,16,(F*4)(*tint),0x88e4)
            gl['glUniformBlockBinding'](program,ubo,0)
            gl['glBindBufferBase'](0x8a11,0,buf)
        if slot>=0:
            gl['glUniform1i'](slot,0)
        textures=(U*2)()
        gl['glGenTextures'](2,textures)
        gl['glActiveTexture'](0x84c1)  # preview color attachment does not shadow sampler unit zero
        gl['glBindTexture'](0x0de1,textures[1])
        gl['glTexImage2D'](0x0de1,0,0x8058,8,8,0,0x1908,0x1401,None)
        fb,vao=U(),U()
        gl['glGenFramebuffers'](1,c.byref(fb))
        gl['glBindFramebuffer'](0x8d40,fb)
        gl['glFramebufferTexture2D'](0x8d40,0x8ce0,0x0de1,textures[1],0)
        need(gl['glCheckFramebufferStatus'](0x8d40)==0x8cd5,'MR_SHADER_PREVIEW','RGBA8 framebuffer unavailable.')
        gl['glActiveTexture'](0x84c0)
        gl['glBindTexture'](0x0de1,textures[0])
        gl['glTexParameteri'](0x0de1,0x2801,0x2600)
        gl['glTexParameteri'](0x0de1,0x2800,0x2600)
        gl['glTexImage2D'](0x0de1,0,0x8058,1,1,0,0x1908,0x1401,(B*4)(*texel))
        gl['glGenVertexArrays'](1,c.byref(vao))
        gl['glBindVertexArray'](vao)
        gl['glViewport'](0,0,8,8)
        gl['glDisable'](0x0bd0)  # no dithering for stable RGBA8 values
        gl['glDrawArrays'](0x0004,0,3)
        pixel,adjacent=(B*4)(),(B*4)()
        gl['glReadPixels'](4,4,1,1,0x1908,0x1401,pixel)
        gl['glReadPixels'](5,4,1,1,0x1908,0x1401,adjacent)
        need(gl['glGetError']()==0,'MR_SHADER_PREVIEW','Driver did not return a valid preview pixel.')
        return {'backend':backend,'rgba':list(pixel),'adjacent_rgba':list(adjacent),'active_bindings':{'Material':ubo!=0xffffffff,'tex':slot>=0}}
