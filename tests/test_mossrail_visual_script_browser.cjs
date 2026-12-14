'use strict';
const assert=require('node:assert/strict');
const cp=require('node:child_process');
const fs=require('node:fs');
const path=require('node:path');
const os=require('node:os');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const project=require('../demos/portable/ronda-neon/input.json');
const root=path.resolve(__dirname,'..');
const base=path.resolve(process.argv[2]||path.join(root,'../runtime06-web'));
const temp=fs.mkdtempSync(path.join(os.tmpdir(),'mossrail-graph-browser-'));
(async()=>{
 const file=path.join(temp,'ronda.html');
 const pack=cp.spawnSync('python3',['tools/portable_runtime/package_visual_script.py',base,'--out',file],{encoding:'utf8',cwd:root});
 assert.equal(pack.status,0,pack.stdout+pack.stderr);
 const keys={left:1,right:2,up:4,down:8,jump:16,interact:32};
 const changes=new Map(project.events.map(e=>[e.frame,e.keys.reduce((s,key)=>s|keys[key],0)]));
 let mask=0;
 const inputs=Array.from({length:200},(_,i)=>{if(changes.has(i))mask=changes.get(i);return mask;});
 const native=cp.spawnSync(path.join(base,'oficina-replay'),[],{
   input:inputs.join('\n')+'\n',encoding:'utf8',maxBuffer:16*1024*1024,timeout:30000
 });
 assert.equal(native.status,0,native.stdout+native.stderr);
 const oracle=native.stdout.trim().split('\n').map(line=>JSON.parse(line));
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM||'/tmp/oficina-editor-chromium/chromium',args:['--no-sandbox']});
 try{
  const page=await browser.newPage({offline:true,isMobile:true,hasTouch:true,viewport:{width:390,height:760}});
  const errors=[];page.on('pageerror',e=>errors.push(String(e)));
  await page.addInitScript(()=>{
    globalThis.MossrailPortableExtensions=[
      {id:'fails',connect:()=>({reset(){},observeFrame(){throw Error('fixture failure')},inspect(){return null}})},
      {id:'mutates',connect:()=>({reset(){},observeFrame(frame){frame.events.length=0},inspect(){return {fixture:true}}})},
    ];
  });
  await page.goto(pathToFileURL(file).href);
  await page.waitForFunction(()=>globalThis.OficinaPortable!==undefined);
  // Real keyboard held in the ordinary RAF-driven game loop (not replay simulation).
  await page.keyboard.down('ArrowRight');
  await page.waitForFunction(()=>OficinaPortable.extensions()['visual-script'].state.state.steps_walked>0);
  await page.keyboard.up('ArrowRight');
  const played=await page.evaluate(masks=>{
    const captures=OficinaPortable.replay(masks);
    const extension=OficinaPortable.extensions();
    const phase=document.querySelector('#portable-visual-script-status').dataset.phase;
    const again=OficinaPortable.replay(masks);
    return {captures,extension,phase,again,againExtension:OficinaPortable.extensions()};
  },inputs);
  assert.deepEqual(played.captures,oracle); // 200 native states, RGBA and PCM hashes unchanged
  assert.deepEqual(played.again,oracle);
  assert.deepEqual(played.extension,played.againExtension);
  assert.equal(played.extension.fails.diagnostic.code,'PORTABLE_EXTENSION');
  assert.equal(played.extension.mutates.ok,true);
  assert.deepEqual(played.extension['visual-script'],{ok:true,state:{
    last_frame:199,total_signals:1,state:{briefed:true,completed:true,goal_frame:178,steps_walked:9},
    recent_signals:[{event_index:0,signal:'objective_complete',frame:178,payload:{frame:178,step_events:9}}]}});
  assert.equal(played.phase,'complete');
  await page.getByRole('button',{name:'Reiniciar',exact:true}).tap();
  await page.locator('[data-phase=waiting]').waitFor();
  assert.equal(await page.evaluate(()=>OficinaPortable.extensions()['visual-script'].state.total_signals),0);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth===innerWidth),true);
  assert.deepEqual(errors,[]);
  console.log('OK offline Chromium: 200 C++/WASM and Linux replay hashes/state; graph signals once from actual frames, live keyboard, touch reset, failure isolation.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>fs.rmSync(temp,{recursive:true,force:true}));
