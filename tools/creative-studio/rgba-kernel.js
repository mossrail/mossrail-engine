/* WebGL2 exact masked RGBA XOR; integer words are tightly packed per texel. */
globalThis.MossRepairGPU=(w,h,a,b,m)=>{
 const canvas=document.createElement('canvas'),g=canvas.getContext('webgl2',{
  premultipliedAlpha:false,antialias:false,preserveDrawingBuffer:true});
 if(!g)return {available:false};
 if(!Number.isInteger(w)||!Number.isInteger(h)||w<1||h<1||w*h>4e6||
    [a,b,m].some(v=>!(v instanceof Uint32Array)||v.length!==w*h)) throw Error("invalid raster job");
 const attach=(kind,src)=>{
  const s=g.createShader(kind);g.shaderSource(s,src);g.compileShader(s);
  if(!g.getShaderParameter(s,g.COMPILE_STATUS))throw Error(g.getShaderInfoLog(s));return s;
 };
 const p=g.createProgram(),vertex=attach(g.VERTEX_SHADER,`#version 300 es\nvoid main(){vec2 v[3]=vec2[3](vec2(-1),vec2(3,-1),vec2(-1,3));gl_Position=vec4(v[gl_VertexID],0,1);}`);
 const fragment=attach(g.FRAGMENT_SHADER,`#version 300 es
 precision highp int; precision highp float;
 uniform highp usampler2D beforeTex;uniform highp usampler2D afterTex;uniform highp usampler2D maskTex;
 layout(location=0) out highp uint repaired;layout(location=1) out highp uint diff;
 void main(){ivec2 xy=ivec2(gl_FragCoord.xy);uint a=texelFetch(beforeTex,xy,0).r;
 repaired=texelFetch(maskTex,xy,0).r==0u?a:texelFetch(afterTex,xy,0).r;diff=repaired^a;}`);
 g.attachShader(p,vertex);g.attachShader(p,fragment);g.linkProgram(p);
 if(!g.getProgramParameter(p,g.LINK_STATUS))throw Error(g.getProgramInfoLog(p));
 g.useProgram(p);
 const texture=(i,pixels)=>{
  g.activeTexture(g.TEXTURE0+i);const t=g.createTexture();g.bindTexture(g.TEXTURE_2D,t);
  g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MIN_FILTER,g.NEAREST);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MAG_FILTER,g.NEAREST);
  g.texImage2D(g.TEXTURE_2D,0,g.R32UI,w,h,0,g.RED_INTEGER,g.UNSIGNED_INT,pixels);return t;
 };
 const fs=g.createFramebuffer();g.bindFramebuffer(g.FRAMEBUFFER,fs);
 const tex=[texture(0,a),texture(1,b),texture(2,m),texture(3,null),texture(4,null)];
 for(let i=0;i<3;i++)g.uniform1i(g.getUniformLocation(p,['beforeTex','afterTex','maskTex'][i]),i);
 const targets=[g.COLOR_ATTACHMENT0,g.COLOR_ATTACHMENT1];
 targets.forEach((e,i)=>g.framebufferTexture2D(g.FRAMEBUFFER,e,g.TEXTURE_2D,tex[i+3],0));
 g.drawBuffers(targets);if(g.checkFramebufferStatus(g.FRAMEBUFFER)!==g.FRAMEBUFFER_COMPLETE)throw Error("invalid uint targets");
 g.viewport(0,0,w,h);g.drawArrays(g.TRIANGLES,0,3);
 const r=targets.map(t=>{g.readBuffer(t);const o=new Uint32Array(w*h);g.readPixels(0,0,w,h,g.RED_INTEGER,g.UNSIGNED_INT,o);return Array.from(o)});
 if(g.getError()!==g.NO_ERROR)throw Error("GL pixel compute failed");
 const ext=g.getExtension('WEBGL_debug_renderer_info'),renderer=g.getParameter(ext?.UNMASKED_RENDERER_WEBGL??g.RENDERER);
 tex.forEach(x=>g.deleteTexture(x));g.deleteFramebuffer(fs);g.deleteProgram(p);g.deleteShader(vertex);g.deleteShader(fragment);
 g.getExtension("WEBGL_lose_context")?.loseContext();
 return {available:true,renderer,result:r[0],diff:r[1]};
};
