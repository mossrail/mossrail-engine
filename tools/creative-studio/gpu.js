/* Explicit headless-compatible GL2 integer-addressed presentation check. */
globalThis.MossGpuPresent=function({w,h,rgba}){
  const c=document.createElement('canvas');c.width=w;c.height=h;
  const g=c.getContext('webgl2',{alpha:true,premultipliedAlpha:false,antialias:false,preserveDrawingBuffer:true});
  if(!g)return {available:false};
  const sh=(kind,src)=>{
    const s=g.createShader(kind);g.shaderSource(s,src);g.compileShader(s);
    if(!g.getShaderParameter(s,g.COMPILE_STATUS))throw Error(g.getShaderInfoLog(s));
    return s;
  };
  const p=g.createProgram();
  const a=sh(g.VERTEX_SHADER,'#version 300 es\nvoid main(){vec2 a[3]=vec2[3](vec2(-1.,-1.),vec2(3.,-1.),vec2(-1.,3.));gl_Position=vec4(a[gl_VertexID],0.,1.);}');
  const b=sh(g.FRAGMENT_SHADER,'#version 300 es\nprecision highp float;precision highp int;precision highp usampler2D;uniform usampler2D src;out uvec4 color;void main(){color=texelFetch(src,ivec2(gl_FragCoord.xy),0);}');
  g.attachShader(p,a);g.attachShader(p,b);g.linkProgram(p);
  if(!g.getProgramParameter(p,g.LINK_STATUS))throw Error(g.getProgramInfoLog(p));
  const texture=bytes=>{
    const t=g.createTexture();g.bindTexture(g.TEXTURE_2D,t);
    g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MIN_FILTER,g.NEAREST);
    g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MAG_FILTER,g.NEAREST);
    g.texImage2D(g.TEXTURE_2D,0,g.RGBA8UI,w,h,0,g.RGBA_INTEGER,g.UNSIGNED_BYTE,bytes);
    return t;
  };
  const tex=texture(rgba),dst=texture(null),fb=g.createFramebuffer();
  g.bindFramebuffer(g.FRAMEBUFFER,fb);g.framebufferTexture2D(g.FRAMEBUFFER,g.COLOR_ATTACHMENT0,g.TEXTURE_2D,dst,0);
  if(g.checkFramebufferStatus(g.FRAMEBUFFER)!==g.FRAMEBUFFER_COMPLETE)throw Error('GPU framebuffer unavailable.');
  g.bindTexture(g.TEXTURE_2D,tex);g.useProgram(p);g.uniform1i(g.getUniformLocation(p,'src'),0);
  g.viewport(0,0,w,h);g.drawArrays(g.TRIANGLES,0,3);
  const pixels=new Uint8Array(w*h*4);g.readPixels(0,0,w,h,g.RGBA_INTEGER,g.UNSIGNED_BYTE,pixels);
  if(g.getError()!==g.NO_ERROR)throw Error('GPU preview pixel readback failed.');
  const ext=g.getExtension('WEBGL_debug_renderer_info');
  const renderer=ext?g.getParameter(ext.UNMASKED_RENDERER_WEBGL):g.getParameter(g.RENDERER);
  g.deleteTexture(tex);g.deleteTexture(dst);g.deleteFramebuffer(fb);g.deleteShader(a);g.deleteShader(b);g.deleteProgram(p);
  g.getExtension('WEBGL_lose_context')?.loseContext();
  return {available:true,renderer,rgba:Array.from(pixels)};
};
