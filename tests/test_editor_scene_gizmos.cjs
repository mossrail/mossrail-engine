'use strict';
const assert=require('node:assert/strict');
const {readFile}=require('node:fs/promises');
const {spawnSync}=require('node:child_process');
const {resolve}=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const panel=process.argv[2]||'tools/scene-editor.html', engine=process.argv[3]||'build/engine';
const scene={version:1,nodes:[
 {id:'Pai',local:{position:[-28,0],rotation_degrees:90,scale:[2,1]}},
 {id:'Filho',parent:'Pai',local:{position:[0,-55]}},
 {id:'Raiz',local:{position:[0,-70]}},
 {id:'Marco',local:{position:[90,90]}},
]};
function closeTo(actual,expected,message){assert(Math.abs(actual-expected)<.2,message+': '+actual+' != '+expected)}
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM||undefined,args:['--no-sandbox','--disable-dev-shm-usage','--disable-gpu','--no-zygote']});
 try{
  const p=await browser.newPage({viewport:{width:1470,height:920},offline:true,acceptDownloads:true});
  p.setDefaultTimeout(7500);
  const errors=[];p.on('pageerror',e=>errors.push(e.message));
  await p.goto(pathToFileURL(resolve(panel)).href);
  await p.locator('#file').setInputFiles({name:'gizmo.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(scene))});
  await p.waitForFunction(()=>document.querySelector('#status').textContent.includes('Importei 4 nós'));
  const choose=id=>p.locator('#tree [data-node="'+id+'"]').click();
  const tool=value=>p.locator('#scene-gizmo-mode').selectOption(value);
  const space=value=>p.locator('#scene-gizmo-space').selectOption(value);
  async function drag(axis,dx,dy){
   const box=await p.locator('#scene-gizmo-'+axis).boundingBox();
   assert(box,'gizmo must be visible');
   const [x,y]=[box.x+box.width/2,box.y+box.height/2];
   await p.mouse.move(x,y);await p.mouse.down();await p.mouse.move(x+dx,y+dy,{steps:4});await p.mouse.up();
  }
  async function output(){
   const dl=p.waitForEvent('download');await p.locator('#export').click();
   const path=await (await dl).path();
   const native=spawnSync(resolve(engine),['scene-graph','resolve',path],{encoding:'utf8'});
   assert.equal(native.status,0,native.stderr);
   return JSON.parse(await readFile(path,'utf8'));
  }
  await p.locator('#smaller').click();
  const zoom=Number((await p.locator('#zoom-status').innerText()).split('%')[0])/100;
  await choose('Filho');await tool('move');await space('local');
  await drag('x',0,30);
  let out=await output();
  closeTo(out.nodes[1].local.position[0],30/zoom/2,'local X follows rotated parent');
  closeTo(out.nodes[1].local.position[1],-55,'local Y unchanged');
  await space('global');await drag('x',30,0);
  out=await output();
  closeTo(out.nodes[1].local.position[1],-55-30/zoom,'global X through parent inverse');
  await p.locator('#undo').click();
  out=await output();closeTo(out.nodes[1].local.position[1],-55,'undo global X');
  await choose('Raiz');await tool('rotate');
  await drag('x',54,54);
  out=await output();closeTo(out.nodes[2].local.rotation_degrees,90,'rotate global quarter-turn');
  await tool('scale');await space('local');await drag('x',0,54);
  out=await output();closeTo(out.nodes[2].local.scale[0],2,'local X scale');closeTo(out.nodes[2].local.scale[1],1,'local Y scale unchanged');
  await choose('Filho');await tool('rotate');await space('global');await drag('x',38,16);
  assert.match(await p.locator('#status').innerText(),/cisalhamento/);
  out=await output();assert.equal(out.nodes[1].local.rotation_degrees,0);
  await p.locator('#png-file').setInputFiles(resolve('games/lume/assets/hero-e0.png'));
  await p.waitForFunction(()=>document.querySelector('#status').textContent==='PNG vinculado ao nó.');
  await p.locator('#pivot-x-art').fill('7.25');await p.locator('#pivot-x-art').blur();
  await p.locator('#pivot-y-art').fill('5');await p.locator('#pivot-y-art').blur();
  out=await output();assert.deepEqual(out.visual.sprites.Filho.pivot,[7.25,5]);
  await p.locator('#undo').click();
  out=await output();assert.notEqual(out.visual.sprites.Filho.pivot[1],5);
  await p.locator('#stage-preview').click();
  assert(await p.locator('#scene-gizmo-x').isHidden());
  assert.deepEqual(errors,[]);
  console.log('Gizmos: posição local/global, rotação, escala, rejeição de cisalhamento, pivô exportado, desfazer, export nativo e Prévia passaram.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
