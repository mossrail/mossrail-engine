"use strict";
const assert=require("node:assert/strict"),path=require("node:path");
const {chromium}=require("playwright");
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.MOSSRAIL_CHROMIUM,headless:true,args:["--no-sandbox","--enable-webgl","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"]});
 try{
   const p=await browser.newPage();await p.addScriptTag({path:path.resolve(__dirname,"../tools/creative-studio/rgba-kernel.js")});
   const report=await p.evaluate(()=>{
     let s=19393;const next=()=>{s^=s<<13;s^=s>>>17;s^=s<<5;return s>>>0};
     const w=512,h=512,n=w*h,a=new Uint32Array(n),b=a.slice(),m=a.slice();let change=0;
     for(let i=0;i<n;i++){a[i]=next();b[i]=next();m[i]=i%3?next():0}
     const r=MossRepairGPU(w,h,a,b,m);
     if(!r.available)throw Error("WebGL2 not available");
     for(let i=0;i<n;i++){const y=m[i]?b[i]:a[i];if(r.result[i]!==y||r.diff[i]!==((y^a[i])>>>0))throw Error("GPU differs at "+i);if(y!==a[i])++change}
     return {renderer:r.renderer,pixels:n,change};
   });
   assert.equal(report.pixels,262144);report.allocated_integer_texture_bytes=report.pixels*4*5;console.log(JSON.stringify(report));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
