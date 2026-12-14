'use strict';
const assert=require('node:assert/strict');
const cp=require('node:child_process');
const crypto=require('node:crypto');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');

const root=path.resolve(__dirname,'..');
const base=path.resolve(process.argv[2]||path.join(root,'../runtime06-web'));
const temp=fs.mkdtempSync(path.join(os.tmpdir(),'mossrail-playtest-browser-'));
const gameInput=require('../demos/portable/ronda-neon/input.json');
const sha=p=>crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const prefix='#mossrail-playtest-';
const fields=['schema','arm','outcome','ticks','level_ticks','events','cells','routes',
              'performance','stability','feedback'].sort();
const allowedEvents=new Set(['goal','coin','jump','step','land','interact','volume_enter','volume_exit',
                             'ability_used','ability_denied','defeated','respawn']);

async function pageFor(browser,file,arm,manual=false){
 const ctx=await browser.newContext({offline:true,acceptDownloads:true,viewport:{width:850,height:780}});
 await ctx.addInitScript(({arm,manual})=>{
  const storageOps=[];
  globalThis.fixtureStorageOps=storageOps;
  for(const method of ['getItem','setItem','removeItem','clear','key']){
   const real=Storage.prototype[method];
   Storage.prototype[method]=function(...args){storageOps.push(method);return real.apply(this,args);};
  }
  Object.defineProperty(crypto,'getRandomValues',{value:array=>{array.fill(arm==='A'?0:255);return array;}});
  if(manual){
   // Test-only clock: queue actual player RAF callbacks and drive the native loop
   // one browser animation tick at a time, without using OficinaPortable.replay.
   let time=100, pending=[];
   window.requestAnimationFrame=callback=>{pending.push(callback);return pending.length;};
   window.fixtureAdvance=count=>{
    for(let i=0;i<count;i++){
     time+=1000/60+0.001;
     const due=pending;pending=[];
     for(const callback of due) callback(time);
    }
   };
  }
 },{arm,manual});
 const page=await ctx.newPage();
 page.setDefaultTimeout(12000);
 const errors=[],requests=[];
 page.on('pageerror',e=>errors.push(String(e)));
 page.on('request',r=>{if(/^https?:/i.test(r.url()))requests.push(r.url());});
 await page.goto(pathToFileURL(file).href,{timeout:25000});
 await page.waitForFunction(()=>globalThis.OficinaPortable?.extensions()?.playtest,undefined,{polling:50,timeout:25000});
 async function clean(){
  assert.deepEqual(await page.evaluate(()=>window.fixtureStorageOps),[]);
  assert.deepEqual(errors,[]);
  assert.deepEqual(requests,[]);
  await ctx.close();
 }
 return {page,clean};
}
const inspect=page=>page.evaluate(()=>OficinaPortable.extensions().playtest.state);
const button=(page,name)=>page.locator(prefix+name);

async function exportJson(page){
 const downloadP=page.waitForEvent('download');
 await button(page,'download').click();
 const download=await downloadP;
 assert.match(download.suggestedFilename(),/\.json$/);
 const filename=await download.path();
 const doc=JSON.parse(fs.readFileSync(filename));
 assert.deepEqual(Object.keys(doc).sort(),fields);
 assert.equal(doc.schema,'mossrail.playtest-session/v1');
 assert.ok(doc.ticks>0&&doc.ticks<=3600);
 assert.ok(doc.cells.length>0&&doc.cells.length<=1024&&doc.routes.length<=1024);
 for(const {x,y,n} of doc.cells){
  assert.ok([x,y,n].every(Number.isInteger)&&x>=0&&x<32&&y>=0&&y<32&&n>0);
 }
 for(const [key,count] of Object.entries(doc.events)){
  assert.ok(allowedEvents.has(key)&&Number.isInteger(count)&&count>0);
 }
 for(const row of doc.routes){
  assert.deepEqual(Object.keys(row).sort(),['from','n','to']);
  assert.ok(row.n>0&&Number.isInteger(row.n));
  assert.equal(row.from.length,2); assert.equal(row.to.length,2);
  assert.ok([...row.from,...row.to].every(n=>Number.isInteger(n)&&n>=0&&n<32));
 }
 assert.doesNotMatch(JSON.stringify(doc),/keeper|pivot|seed|timestamp|uuid|userAgent|localhost/);
 return doc;
}

(async()=>{
 const source=path.join(base,'index.html'), identity=path.join(base,'IDENTIDADE.json');
 const pinned=[sha(source),sha(identity)];
 const file=path.join(temp,'playtest.html');
 const pack=cp.spawnSync('python3',['tools/portable_runtime/package_playtest.py',base,'--out',file],
                          {cwd:root,encoding:'utf8',timeout:30000});
 assert.equal(pack.status,0,pack.stdout+pack.stderr);
 const receipt=JSON.parse(pack.stdout);
 assert.equal(receipt.wasm_sha256,JSON.parse(fs.readFileSync(identity)).wasm_sha256);

 const browser=await chromium.launch({executablePath:process.env.CHROMIUM||'/tmp/mossrail-select-chromium',
                                      args:['--no-sandbox'],timeout:25000});
 try{
  const a=await pageFor(browser,file,'A');
  const page=a.page;
  const panel=button(page,'panel');
  assert.ok(await panel.isVisible());
  assert.equal((await inspect(page)).ticks,0);
  assert.equal((await inspect(page)).state,'idle');
  await page.keyboard.down('ArrowRight');
  await page.waitForFunction(()=>OficinaPortable.state().entities.find(e=>e.id==='player').pivot[0]>=90);
  await page.keyboard.up('ArrowRight');
  assert.equal((await inspect(page)).ticks,0); // real native movement without consent
  assert.equal(await button(page,'download').isDisabled(),true);
  await page.locator('#reset').click();

  await button(page,'start').click();
  assert.equal((await inspect(page)).arm,'A');
  await page.evaluate(()=>document.activeElement?.blur());
  await page.keyboard.down('ArrowLeft');
  await page.waitForFunction(()=>OficinaPortable.state().entities.find(e=>e.id==='player').pivot[0]<=60);
  await page.keyboard.up('ArrowLeft');
  await button(page,'abandon').click();
  await button(page,'rating').selectOption('5');
  await panel.getByRole('button',{name:'Registrar avaliação',exact:true}).click();
  const local=await exportJson(page);
  assert.equal(local.arm,'A');
  assert.equal(local.outcome,'abandoned');
  assert.equal(local.feedback,5);
  assert.ok(local.performance.samples>0&&local.performance.total_ms>0&&local.performance.max_ms>0);
  assert.ok(local.cells.length>=2&&local.routes.length>=1);
  assert.deepEqual(local.stability,{errors:0});
  await button(page,'withdraw').click();
  assert.equal(await button(page,'download').isDisabled(),true);
  assert.equal((await inspect(page)).state,'idle');
  assert.equal((await inspect(page)).ticks,0);

  await button(page,'start').click();
  await page.waitForFunction(()=>OficinaPortable.extensions().playtest.state.ticks>3);
  await button(page,'stop').click();
  const stopped=await exportJson(page);
  assert.equal(stopped.outcome,'stopped');
  assert.equal(stopped.feedback,null);
  await a.clean();

  const b=await pageFor(browser,file,'B',true);
  const p=b.page;
  await button(p,'start').click();
  assert.equal((await inspect(p)).arm,'B');
  await p.evaluate(()=>document.activeElement?.blur());
  const keys={right:'ArrowRight',up:'ArrowUp',interact:'e',left:'ArrowLeft',down:'ArrowDown',jump:'Space'};
  let active=[], frame=0, warm=true;
  for(const e of gameInput.events){
   if(e.frame>=180)break;
   if(e.frame>frame){
    await p.evaluate(n=>window.fixtureAdvance(n),e.frame-frame+(warm?1:0));
    warm=false;
    assert.equal(await p.evaluate(()=>OficinaPortable.frame()),e.frame);
   }
   for(const k of active.filter(k=>!e.keys.includes(k))) await p.keyboard.up(keys[k]);
   for(const k of e.keys.filter(k=>!active.includes(k))) await p.keyboard.down(keys[k]);
   frame=e.frame;
   active=e.keys;
  }
  if(frame<180)await p.evaluate(n=>window.fixtureAdvance(n),180-frame);
  for(const k of active) await p.keyboard.up(keys[k]);
  assert.equal(await p.evaluate(()=>OficinaPortable.state().goal),true);
  const completion=await exportJson(p);
  assert.equal(completion.arm,'B');
  assert.equal(completion.outcome,'completed');
  assert.equal(completion.events.goal,1);
  assert.ok(completion.events.interact>=1);
  assert.ok(completion.level_ticks>=170&&completion.level_ticks<=180);
  assert.ok(completion.cells.length>=3&&completion.routes.length>=2);
  await button(p,'withdraw').click();
  assert.equal(await button(p,'download').isDisabled(),true);
  await b.clean();

  assert.deepEqual([sha(source),sha(identity)],pinned);
  console.log('OK Chromium offline: explicit opt-in and deletion, real RAF cadence, A/B host input emulation, native Ronda goal from keyboard events, coarse routes, stop/abandon/feedback/download, zero storage/HTTP, verified original WASM.');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>fs.rmSync(temp,{recursive:true,force:true}));
