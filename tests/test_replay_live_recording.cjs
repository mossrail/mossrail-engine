'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const {dirname,join,resolve}=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
(async()=>{
 const built=resolve(process.argv[2]);
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM||undefined,args:[
  '--no-sandbox','--disable-background-timer-throttling','--disable-renderer-backgrounding',
  '--disable-backgrounding-occluded-windows','--disable-gpu','--no-zygote'
 ]});
 try{
 const p=await browser.newPage({offline:true,acceptDownloads:true,viewport:{width:844,height:650}});
 p.setDefaultTimeout(15000);
 const failed=[];p.on('pageerror',e=>failed.push(e.message));p.on('request',r=>{if(/^https?:/.test(r.url()))failed.push('network')});
 await p.goto(pathToFileURL(built).href);
 await p.locator('#record-replay').click();
 await p.keyboard.down('ArrowRight');
 await p.waitForFunction(()=>globalThis.OficinaPortable.frame()>=20);
 await p.keyboard.up('ArrowRight');
 await p.waitForFunction(()=>globalThis.OficinaPortable.frame()>=24);
 await p.locator('#record-replay').click();
 const upcoming=p.waitForEvent('download');
 await p.locator('#download-replay').click();
 const file=await (await upcoming).path();
 const read=JSON.parse(await fs.readFile(file,'utf8'));
 const meta=JSON.parse(await fs.readFile(join(dirname(built),'IDENTIDADE.json'),'utf8'));
 assert.equal(read.schema,'mossrail.portable-capture/v1');
 assert.equal(read.seed,meta.seed);
 assert.equal(read.fps,60);assert.deepEqual(read.resolution,[320,180]);
 assert(read.frames.length>=24&&read.frames.length<180);
 assert(read.input.events.some(x=>x.keys.includes('right')));
 const bits={left:1,right:2,up:4,down:8,jump:16,interact:32};
 const changes=new Map(read.input.events.map(x=>[x.frame,x.keys.reduce((a,k)=>a|bits[k],0)]));
 let current=0;
 const masks=read.frames.map((r,i)=>{assert.equal(r.state.frame,i);return current=changes.get(i)??current});
 const rerun=await p.evaluate(keys=>globalThis.OficinaPortable.replay(keys),masks);
 assert.deepEqual(rerun,read.frames);
 const out=process.env.MOSSRAIL_REPLAY_RECORD_OUT;
 if(out)await fs.copyFile(file,out);
 const editor=pathToFileURL(resolve('tools/scene-editor.html')).href;
 await p.goto(editor);
 await p.locator('.file-menu summary').getByText('Ferramentas',{exact:true}).click();
 await p.locator('#scene-open-replay').click();
 await p.waitForURL('**/replay-inspector.html');
 await p.locator('#ri-file-a').setInputFiles({name:'replay-live.json',mimeType:'application/json',buffer:await fs.readFile(file)});
 await p.waitForFunction(()=>document.querySelector('#ri-status').textContent.includes('Abri replay-live.json.'));
 assert.match(await p.locator('#ri-a-meta').innerText(),new RegExp('seed '+read.seed));
 await p.locator('#ri-next').click();
 await p.locator('a[href="scene-editor.html"]').click();
 await p.waitForURL(editor);
 assert.deepEqual(failed,[]);
 console.log(JSON.stringify({actual_keyboard_capture:true,editor_inspector_roundtrip:true,offline:true,states_rgba_pcm_reproduced:read.frames.length,seed:read.seed}));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
