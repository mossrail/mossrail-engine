"""One real instanced draw for a cutout texture batch on headless Mesa GLES."""
from array import array
import ctypes as c
from PIL import Image
from mossrail_document import fail
from mossrail_shader_compute import egl_context, bindings

I,U,P,S,F,B = c.c_int,c.c_uint,c.c_void_p,c.c_char_p,c.c_float,c.c_ubyte
PI,PU,PS = c.POINTER(I),c.POINTER(U),c.POINTER(S)

VERT = b"""#version 310 es
precision highp float;
layout(location=0) in vec4 dst;
layout(location=1) in vec4 src;
layout(location=2) in vec4 tint;
uniform vec2 canvas;
out vec2 pixel;
flat out vec4 color;
void main() {
    vec2 corner=vec2(gl_VertexID & 1, (gl_VertexID >> 1) & 1);
    gl_Position=vec4(2.0*(dst.xy+corner*dst.zw)/canvas-1.0,0.0,1.0);
    pixel=src.xy+corner*src.zw;
    color=tint;
}
"""
FRAG = b"""#version 310 es
precision highp float;
uniform highp sampler2D sheet;
in vec2 pixel;
flat in vec4 color;
layout(location=0) out vec4 result;
void main() {
    vec4 texel=texelFetch(sheet,ivec2(floor(pixel)),0);
    if (texel.a < 0.5) discard;
    vec3 rgb=floor(texel.rgb*255.0+0.5);
    if (color.a == 1.0) rgb=vec3(floor((dot(rgb,vec3(77.0,150.0,29.0))+128.0)/256.0));
    if (color.a == 2.0) rgb=vec3(255.0)-rgb;
    result=vec4(floor(rgb*color.rgb/255.0+0.5)/255.0,1.0);
}
"""

def need(ok,msg):
    if not ok:
        fail('MR_RENDER2D_GLES',msg)

def pack(commands):
    """commands: (ref, RGBA, x, y, destination width/height, tint RGB, shader mode)."""
    atlas=Image.new('RGBA',(1024,1024))
    items={}
    ax=ay=row=0
    args=array('f')
    for key,img,x,y,w,h,tint,mode in commands:
        iw,ih=img.size
        if key not in items:
            need(iw<=1024 and ih<=1024 and img.mode=='RGBA', 'GLES atlas accepts bounded RGBA cutouts.')
            hist=img.getchannel('A').histogram()
            need(hist[0]+hist[255]==iw*ih, 'GLES batch requires binary source alpha; use the CPU pass for translucent sprites.')
            if ax+iw>1024:
                ax=0; ay+=row; row=0
            need(ay+ih<=1024,'GLES batch exceeds the single 1024x1024 atlas.')
            atlas.paste(img,(ax,ay))
            items[key]=(ax,ay,iw,ih)
            ax+=iw
            row=max(row,ih)
        args.extend((x,y,w,h,*items[key],*tint,('tint','monochrome','invert').index(mode)))
    return atlas,args

def draw(size,clear,commands):
    """Draw ordered texture instances, then read an exact RGBA target."""
    w,h=size
    atlas,args=pack(commands)
    if not commands:
        return Image.new('RGBA',size,clear), {'draw_calls':0,'instances':0}
    with egl_context('gles') as (lib,backend):
        gl=bindings(lib,{
            'glCreateShader':(U,U),'glShaderSource':(None,U,I,PS,PI),
            'glCompileShader':(None,U),'glGetShaderiv':(None,U,U,PI),
            'glGetShaderInfoLog':(None,U,I,PI,P),'glCreateProgram':(U,),
            'glAttachShader':(None,U,U),'glLinkProgram':(None,U),
            'glGetProgramiv':(None,U,U,PI),'glGetProgramInfoLog':(None,U,I,PI,P),
            'glUseProgram':(None,U),'glGetUniformLocation':(I,U,S),
            'glUniform1i':(None,I,I),'glUniform2f':(None,I,F,F),
            'glGenBuffers':(None,I,PU),'glBindBuffer':(None,U,U),
            'glBufferData':(None,U,c.c_ssize_t,P,U),
            'glGenTextures':(None,I,PU),'glActiveTexture':(None,U),
            'glBindTexture':(None,U,U),'glTexParameteri':(None,U,U,I),
            'glTexImage2D':(None,U,I,I,I,I,I,U,U,P),
            'glGenFramebuffers':(None,I,PU),'glBindFramebuffer':(None,U,U),
            'glFramebufferTexture2D':(None,U,U,U,U,I),'glCheckFramebufferStatus':(U,U),
            'glGenVertexArrays':(None,I,PU),'glBindVertexArray':(None,U),
            'glEnableVertexAttribArray':(None,U),'glVertexAttribPointer':(None,U,I,U,B,I,P),
            'glVertexAttribDivisor':(None,U,U),'glViewport':(None,I,I,I,I),
            'glDisable':(None,U),'glClearColor':(None,F,F,F,F),'glClear':(None,U),
            'glDrawArraysInstanced':(None,U,I,I,I),'glReadPixels':(None,I,I,I,I,U,U,P),
            'glGetError':(U,),
        })

        def check(obj,kind,token):
            status=I()
            gl['glGet'+kind+'iv'](obj,token,c.byref(status))
            if not status.value:
                log=c.create_string_buffer(1024)
                gl['glGet'+kind+'InfoLog'](obj,len(log),None,log)
                fail('MR_RENDER2D_GLES_SHADER','Fixed renderer shader did not build.',
                     log=log.value.decode('utf-8','replace')[:768])

        p=gl['glCreateProgram']()
        for stage,source in ((0x8B31,VERT),(0x8B30,FRAG)):
            shader=gl['glCreateShader'](stage)
            gl['glShaderSource'](shader,1,c.byref(S(source)),c.byref(I(len(source))))
            gl['glCompileShader'](shader)
            check(shader,'Shader',0x8B81)
            gl['glAttachShader'](p,shader)
        gl['glLinkProgram'](p)
        check(p,'Program',0x8B82)
        gl['glUseProgram'](p)
        gl['glUniform2f'](gl['glGetUniformLocation'](p,b'canvas'),w,h)
        gl['glUniform1i'](gl['glGetUniformLocation'](p,b'sheet'),0)
        textures=(U*2)()
        gl['glGenTextures'](2,textures)
        def texture(unit,name,width,height,data):
            gl['glActiveTexture'](0x84C0+unit)
            gl['glBindTexture'](0x0DE1,name)
            gl['glTexParameteri'](0x0DE1,0x2801,0x2600)
            gl['glTexParameteri'](0x0DE1,0x2800,0x2600)
            gl['glTexImage2D'](0x0DE1,0,0x8058,width,height,0,0x1908,0x1401,data)
        texture(0,textures[0],1024,1024,atlas.tobytes())
        texture(1,textures[1],w,h,None)
        fb,vao,vbo=U(),U(),U()
        gl['glGenFramebuffers'](1,c.byref(fb))
        gl['glBindFramebuffer'](0x8D40,fb)
        gl['glFramebufferTexture2D'](0x8D40,0x8CE0,0x0DE1,textures[1],0)
        need(gl['glCheckFramebufferStatus'](0x8D40)==0x8CD5,'GLES batch framebuffer incomplete.')
        gl['glGenVertexArrays'](1,c.byref(vao))
        gl['glBindVertexArray'](vao)
        gl['glGenBuffers'](1,c.byref(vbo))
        gl['glBindBuffer'](0x8892,vbo)
        data=args.tobytes()
        gl['glBufferData'](0x8892,len(data),data,0x88E4)
        for index,n,offset in ((0,4,0),(1,4,16),(2,4,32)):
            gl['glEnableVertexAttribArray'](index)
            gl['glVertexAttribPointer'](index,n,0x1406,0,48,P(offset))
            gl['glVertexAttribDivisor'](index,1)
        gl['glViewport'](0,0,w,h)
        for state in (0x0BD0,0x0BE2,0x0B71,0x0B44,0x0C11):
            gl['glDisable'](state)
        gl['glClearColor'](*(x/255 for x in clear))
        gl['glClear'](0x4000)
        gl['glDrawArraysInstanced'](0x0005,0,4,len(commands))
        pixels=(B*(w*h*4))()
        gl['glReadPixels'](0,0,w,h,0x1908,0x1401,pixels)
        need(gl['glGetError']()==0,'GLES instanced draw/readback failed.')
        return Image.frombytes('RGBA',size,bytes(pixels)), {'draw_calls':1,'instances':len(commands),'backend':backend}
