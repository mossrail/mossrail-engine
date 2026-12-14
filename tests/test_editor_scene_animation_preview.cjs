'use strict';
const assert=require('node:assert/strict');
const {resolve}=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROMIUM||undefined,args:['--no-sandbox','--disable-gpu','--no-zygote']});
 try{
 const p=await b.newPage({offline:true,viewport:{width:1450,height:900}});
 p.setDefaultTimeout(12000);
 const errors=[];p.on('pageerror',e=>errors.push(e.message));
 await p.goto(pathToFileURL(resolve('tools/scene-editor.html')).href);
 const f={version:1,nodes:[{id:'Ator',local:{position:[0,0]}},{id:'Marco',local:{position:[100,0]}}]};
 await p.locator('#file').setInputFiles({name:'pose.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(f))});
 await p.waitForFunction(()=>document.querySelector('#status').textContent.includes('pose.json'));
 await p.locator('#png-file').setInputFiles(resolve('games/lume/assets/hero-e0.png'));
 await p.waitForFunction(()=>document.querySelector('#status').textContent==='PNG vinculado ao nó.');
 await p.locator('#tab-timeline').click();
 await p.locator('#motion-key').click();
 await p.locator('#motion-time').fill('1');
 await p.locator('#stage-scene').click();
 await p.locator('#x').fill('84');await p.locator('#x').blur();
 await p.locator('#motion-key').click();
 assert.equal(await p.locator('#motion-keys button').count(),2);
 async function pose(t){
  await p.locator('#motion-time').fill(String(t));
  await p.waitForTimeout(100);
  return p.locator('#canvas').evaluate(c=>Array.from(c.getContext('2d').getImageData(0,0,c.width,c.height).data));
 }
 const left=await pose(0),center=await pose(.5),right=await pose(1);
 const changed=(a,b)=>a.reduce((s,n,i)=>s+Number(n!==b[i]),0);
 assert(changed(left,center)>20&&changed(right,center)>20&&changed(left,right)>20);
 const repeatDelta=changed(left,await pose(0));
 assert(repeatDelta<Math.min(changed(left,center),changed(left,right))/5,'repeat must stay much closer to first pose than to other times');
 assert.equal(await p.locator('#x').inputValue(),'84','timeline preview must not change base transform');
 assert.deepEqual(errors,[]);
 console.log(JSON.stringify({real_sprite_samples:3,seek_repeat_verified:true,repeat_channel_difference:repeatDelta,editor_source_transform_unmodified:true}));
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
