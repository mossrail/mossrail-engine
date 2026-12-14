/* Real presentation of C++ WASM's RGBA bytes. No game simulation or authored shader input. */
(function (scope) {
  'use strict';
  const SHADER=`
@group(0) @binding(0) var src: texture_2d<f32>;
@vertex fn vertex(@builtin(vertex_index) i:u32)->@builtin(position) vec4f {
  let points=array<vec2f,3>(vec2f(-1,-1),vec2f(3,-1),vec2f(-1,3));
  return vec4f(points[i],0,1);
}
@fragment fn fragment(@builtin(position) p:vec4f)->@location(0) vec4f {
  let v=textureLoad(src,vec2i(p.xy),0);
  return vec4f(v.rgb*v.a,1);
}
`;
  const MAX_PIXELS=1024*1024;
  function timeout(task, milliseconds, onLate) {
    return new Promise((resolve,reject)=>{
      let expired=false;
      const timer=setTimeout(()=>{expired=true;reject(new Error('Presenter probe timed out'));},milliseconds);
      Promise.resolve(task).then(value=>{
        if(expired){onLate?.(value);return;}
        clearTimeout(timer);resolve(value);
      },error=>{
        if(expired)return;
        clearTimeout(timer);reject(error);
      });
    });
  }

  async function create(canvas,width,height,{preferWebGPU=true}={}) {
    if(!(canvas instanceof HTMLCanvasElement)||!Number.isInteger(width)||!Number.isInteger(height)||
       width<1||height<1||width>2048||height>2048||width*height>MAX_PIXELS)
      throw new Error('Invalid portable presentation surface.');
    canvas.width=width;canvas.height=height;
    const latest=new Uint8ClampedArray(width*height*4);
    let presented=0, gpuUploads=0, canvasWrites=0, reason=null, mode='initializing', closed=false;
    let alternate=null, ctx2d=null, bitmap=null, gpu=null, initializingDevice=null, reading=false;
    function draw2D() {
      bitmap.data.set(latest);
      ctx2d.putImageData(bitmap,0,0);
      canvasWrites++;
    }
    function fallback(code) {
      if(closed||mode==='canvas2d')return;
      if(alternate?.isConnected)alternate.replaceWith(canvas);
      mode='canvas2d';reason=code;
      const old=gpu;gpu=null;
      if(old){old.context.unconfigure();old.texture.destroy();old.device.destroy();}
      ctx2d=canvas.getContext('2d',{alpha:false});
      if(!ctx2d)throw new Error('Canvas2D presenter unavailable.');
      bitmap=ctx2d.createImageData(width,height);
      if(presented)draw2D();
    }
    const selected=new URLSearchParams(scope.location.search).get('presenter');
    if(!preferWebGPU||selected==='canvas2d')fallback('forced-canvas2d');
    else if(!scope.navigator.gpu)fallback('webgpu-api-unavailable');
    else {
      try {
        const adapter=await timeout(scope.navigator.gpu.requestAdapter({powerPreference:'low-power'}),2200);
        if(!adapter)fallback('webgpu-adapter-unavailable');
        else {
          const device=initializingDevice=await timeout(adapter.requestDevice(),2200,d=>d.destroy());
          if(width>device.limits.maxTextureDimension2D||height>device.limits.maxTextureDimension2D)
            throw new Error('Presenter dimensions exceed adapter limits.');
          alternate=canvas.cloneNode(false);alternate.width=width;alternate.height=height;
          const context=alternate.getContext('webgpu');
          if(!context)throw new Error('Could not claim GPU surface.');
          device.pushErrorScope('validation');
          const format='rgba8unorm';
          context.configure({device,format,alphaMode:'opaque'});
          const texture=device.createTexture({size:[width,height,1],format,
            usage:GPUTextureUsage.TEXTURE_BINDING|GPUTextureUsage.COPY_DST|GPUTextureUsage.COPY_SRC});
          const module=device.createShaderModule({code:SHADER});
          const pipeline=device.createRenderPipeline({layout:'auto',
            vertex:{module,entryPoint:'vertex'},fragment:{module,entryPoint:'fragment',targets:[{format}]},
            primitive:{topology:'triangle-list'}});
          const group=device.createBindGroup({layout:pipeline.getBindGroupLayout(0),
            entries:[{binding:0,resource:texture.createView()}]});
          if(await timeout(device.popErrorScope(),2200))throw new Error('WebGPU pipeline validation failed.');
          const declaresFallback=adapter.info?.isFallbackAdapter??adapter.isFallbackAdapter??null;
          gpu={context,texture,device,pipeline,group,declaresFallback};
          initializingDevice=null;
          canvas.replaceWith(alternate);
          mode='webgpu';
          device.lost.then(()=>{if(!closed&&gpu?.device===device)fallback('webgpu-device-lost');});
          device.addEventListener('uncapturederror',event=>{
            event.preventDefault();
            if(!closed&&gpu?.device===device)fallback('webgpu-submission-error');
          });
        }
      } catch {
        initializingDevice?.destroy();
        initializingDevice=null;
        fallback('webgpu-initialization-failed');
      }
    }
    function inspect(){
      return {backend:mode,reason,width,height,presented_frames:presented,gpu_uploads:gpuUploads,
              canvas_writes:canvasWrites,adapter_claims_fallback:gpu?.declaresFallback??null,
              physical_acceleration_verified:false,closed};
    }
    function present(bytes) {
      if(closed)throw new Error('Presenter closed.');
      if(!(bytes instanceof Uint8Array||bytes instanceof Uint8ClampedArray)||bytes.byteLength!==latest.byteLength)
        throw new Error('Unexpected RGBA frame size.');
      latest.set(bytes);
      presented++;
      if(!gpu){draw2D();return;}
      try {
        const {device,context,texture,pipeline,group}=gpu;
        device.queue.writeTexture({texture},latest,{bytesPerRow:width*4,rowsPerImage:height},[width,height,1]);
        const encoder=device.createCommandEncoder();
        const render=encoder.beginRenderPass({colorAttachments:[{
          view:context.getCurrentTexture().createView(),clearValue:{r:0,g:0,b:0,a:1},loadOp:'clear',storeOp:'store'
        }]});
        render.setPipeline(pipeline);render.setBindGroup(0,group);render.draw(3);render.end();
        device.queue.submit([encoder.finish()]);
        gpuUploads++;
      } catch { fallback('webgpu-submission-failed'); }
    }
    async function readback() {
      if(closed||!presented||reading)throw new Error('No available frame readback.');
      if(!gpu) return {backend:'canvas2d',kind:'canvas-bitmap-rgba',width,height,
                       bytes:new Uint8Array(ctx2d.getImageData(0,0,width,height).data)};
      const {device,texture}=gpu;
      const stride=Math.ceil(width*4/256)*256;
      let buffer=null;
      reading=true;
      try{
        buffer=device.createBuffer({size:stride*height,usage:GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ});
        const encoder=device.createCommandEncoder();
        encoder.copyTextureToBuffer({texture},{buffer,bytesPerRow:stride,rowsPerImage:height},[width,height,1]);
        device.queue.submit([encoder.finish()]);
        await buffer.mapAsync(GPUMapMode.READ);
        const source=new Uint8Array(buffer.getMappedRange()), pixels=new Uint8Array(latest.length);
        for(let y=0;y<height;y++)pixels.set(source.subarray(y*stride,y*stride+width*4),y*width*4);
        buffer.unmap();
        return {backend:'webgpu',kind:'gpu-upload-texture-rgba',width,height,bytes:pixels};
      }finally{buffer?.destroy();reading=false;}
    }
    function close(){
      if(closed)return;
      if(gpu)fallback('closed');
      closed=true;
    }
    return Object.freeze({inspect,present,readback,close});
  }
  scope.MossrailWebGPUPlatform=Object.freeze({create});
})(globalThis);
