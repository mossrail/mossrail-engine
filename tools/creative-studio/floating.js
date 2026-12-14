'use strict';
const n=location.hash.slice(1),s=document.querySelector('#floating-status');
if(/^[a-f0-9]{32}$/.test(n)){
  const c=new BroadcastChannel('mossrail-preview-'+n);
  const p=document.querySelector('#preview');
  c.onmessage=({data})=>{
    if(!data?.frame)return;
    const f=data.frame;p.width=f.w;p.height=f.h;
    p.getContext('2d').putImageData(new ImageData(Uint8ClampedArray.from(f.rgba),f.w,f.h),0,0);
    globalThis.mossFloatingFrame=f;s.textContent=data.label+' · sincronizado';
  };
  c.postMessage('ready');
}else s.textContent='Abra esta janela pelo Creative Studio.';
