'use strict';
const assert=require('node:assert/strict');
const {readFile,writeFile,mkdtemp,cp,rm}=require('node:fs/promises');
const {tmpdir}=require('node:os');
const {join}=require('node:path');
const {resolve}=require('node:path');
const {pathToFileURL}=require('node:url');
const {spawnSync}=require('node:child_process');
const {chromium}=require('playwright');
const editor=process.argv[2]||'tools/scene-editor.html',engine=process.argv[3]||'build/engine';
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM||undefined, args:['--no-sandbox','--disable-dev-shm-usage','--disable-gpu','--no-zygote','--disable-background-timer-throttling']});
 try{
  const p=await browser.newPage({viewport:{width:1450,height:900},offline:true,acceptDownloads:true});
  p.setDefaultTimeout(8000);
  const errors=[];p.on('pageerror',e=>errors.push(e.message));
  await p.goto(pathToFileURL(resolve(editor)).href);
  const file=p.locator('#file');
  const src={version:1,nodes:[{id:'A',local:{position:[142,93]},collider2d:{box:[-12,-12,24,24]}}]};
  async function load(data,name){
   await file.setInputFiles({name,mimeType:'application/json',buffer:Buffer.from(JSON.stringify(data))});
   await p.waitForFunction(filename=>document.querySelector('#status').textContent.includes(filename),name);
  }
  async function menu(name,button){
   await p.locator('.file-menu summary').getByText(name,{exact:true}).click();
   await p.locator(button).click();
  }
  function image(){return p.locator('#canvas').evaluate(c=>{
   const side=110,x=Math.round(c.width/2-side/2),y=Math.round(c.height/2-side/2);
   return Array.from(c.getContext('2d').getImageData(x,y,side,side).data);
  })}
  const difference=(a,b)=>a.reduce((s,n,i)=>s+Number(n!==b[i]),0);
  await load(src,'effects.json');
  const base=await image();
  await menu('Ferramentas','#scene-show-colliders');
  assert(difference(base,await image())>100);
  await menu('Ferramentas','#scene-show-colliders');
  assert.equal(difference(base,await image()),0);
  await p.locator('#stage-preview').click();
  const dark=await image();
  await p.locator('#stage-scene').click();
  await menu('Editar','#scene-fx-open');
  await p.locator('#scene-fx-anchor').click();
  await p.locator('#scene-fx-light').check();
  await p.locator('#scene-fx-particles').check();
  await p.locator('#scene-fx-audio').check();
  await p.locator('#scene-fx-listen').click();
  await p.waitForFunction(()=>document.querySelector('#scene-fx-status').textContent.includes('em reprodução'));
  await p.locator('#scene-fx-save').click();
  assert.equal(difference(base,await image()),0,'effects must not paint on edit canvas');
  await p.locator('#stage-preview').click();
  const lit=await image();assert(difference(dark,lit)>3000,'substantial light applied in preview');
  await p.locator('#tab-timeline').click();
  const seek=async value=>{await p.locator('#motion-time').fill(String(value));return image()};
  const later=await seek(.5);
  assert(difference(lit,later)>0,'particles should move with timeline');
  assert.equal(difference(later,await seek(.5)),0,'fixed-time particle preview is deterministic');
  const downloaded=p.waitForEvent('download');await p.locator('#export').click();
  const path=await (await downloaded).path();
  const doc=JSON.parse(await readFile(path,'utf8'));
  assert.equal(doc.editor_effects.light,true);
  assert.equal(doc.editor_effects.particles,true);
  assert.equal(doc.editor_effects.audio,true);
  assert.deepEqual(doc.editor_effects.anchor,[142,93]);
  const check=spawnSync(resolve(engine),['scene-graph','resolve',path],{encoding:'utf8'});
  assert.equal(check.status,0,check.stderr);
  if(process.argv.includes('--runtime-roundtrip')){
   const tmp=await mkdtemp(join(tmpdir(),'mossrail-fx-editor-runtime-'));
   try{
    const project=join(tmp,'project');
    await cp(resolve('demos/portable/ronda-neon'),project,{recursive:true});
    const manifest=join(project,'project.json'),scene=join(project,'edited.scene.json');
    const base=JSON.parse(await readFile(manifest,'utf8'));
    await writeFile(manifest,JSON.stringify({...base,collision_scene:'edited.scene.json'}));
    async function native(name,payload){
     await writeFile(scene,JSON.stringify(payload));
     const out=join(tmp,name);
     const r=spawnSync(resolve(engine),['--project',project,'--frames','29','--capture','1','--scale','1','--out',out],{encoding:'utf8'});
     assert.equal(r.status,0,r.stderr);
     return Promise.all(['screenshot.png','audio.wav','telemetry.json'].map(f=>readFile(join(out,f))));
    }
    const plain=await native('without',src),authored=await native('with',doc);
    assert(!plain[0].equals(authored[0]),'editor recipe must change native pixels');
    assert(!plain[1].equals(authored[1]),'editor recipe must change native audio');
    assert(plain[2].equals(authored[2]),'FX does not mutate simulation state');
    console.log('Editor JSON -> C++: pixels and WAV changed; telemetry identical.');
   }finally{await rm(tmp,{recursive:true,force:true})}
  }
  await p.reload();await p.locator('#stage-preview').click();
  assert(difference(dark,await image())>3000,'persistent effect must render after reload');
  await p.locator('#file').setInputFiles({name:'invalid.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify({...doc,editor_effects:{...doc.editor_effects,rate:999}}))});
  await p.waitForFunction(()=>document.querySelector('#status').textContent.startsWith('Não importei:'));
  assert(difference(dark,await image())>3000,'invalid import must not erase scene');
  assert.deepEqual(errors,[]);
  console.log('Prévia: colisor visível, luz 2D, partículas determinísticas na linha do tempo, Web Audio, export e recarga passaram.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
