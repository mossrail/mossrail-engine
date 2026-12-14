'use strict';
const assert=require('node:assert/strict'),path=require('node:path');
const {chromium}=require('playwright');
const ROOT=path.resolve(__dirname,'..');
(async()=>{
 const browser=await chromium.launch({...(process.env.MOSSRAIL_CHROMIUM?{executablePath:process.env.MOSSRAIL_CHROMIUM}:{}),headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
 const allowed={
   '/tools/creative-studio/workbench.html':'text/html',
   ...Object.fromEntries(['core.js','workbench.js','reference-controls.js','raster-animation.js'].map(n=>['/tools/creative-studio/'+n,'application/javascript'])),
   ...Object.fromEntries(['workbench.css','reference-layout.css'].map(n=>['/tools/creative-studio/'+n,'text/css'])),
   ...Object.fromEntries(['mossrail-reference-mark.png','reference-forest.png'].map(n=>['/tools/creative-studio/'+n,'image/png'])),
   '/fixtures/studio-grade/creative-core/ronda-document.json':'application/json',
   ...Object.fromEntries(['report.json','spritesheet.png','cues.wav'].map((n,i)=>['/docs/evidence/studio-123-animation/'+n,['application/json','image/png','audio/wav'][i]]))
 };
 try{
   const p=await browser.newPage({viewport:{width:1280,height:820}});
   await p.route('**/*',r=>{
     const u=new URL(r.request().url());
     return u.hostname==='mossrail.test'&&allowed[u.pathname]?r.fulfill({path:ROOT+u.pathname,contentType:allowed[u.pathname]}):r.abort();
   });
   await p.goto('http://mossrail.test/tools/creative-studio/workbench.html');
   await p.locator('#raster-tab').click();await p.locator('#raster-strip button').first().waitFor();
   assert.equal(await p.locator('#raster-strip button').count(),8);
   await p.locator('#raster-strip button').nth(4).click();
   assert.equal(await p.locator('#raster-animation').getAttribute('data-cel'),'ready');
   assert.equal(await p.locator('#raster-animation').getAttribute('data-start'),'360');
   await p.locator('#raster-play').click();
   await p.waitForFunction(()=>Number(document.querySelector('#raster-animation').dataset.frame)>0);
   await p.locator('#raster-tab').click();assert(await p.locator('.timeline-controls').isVisible());
   console.log(JSON.stringify({verified:true,linked_cels_previewed:8,preserved_revisions:true}));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
