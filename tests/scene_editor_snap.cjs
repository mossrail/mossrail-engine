'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {spawnSync}=require('node:child_process');
const {chromium}=require('playwright');
const math=require('../tools/editor-scene-snap');
const chosen=process.argv[2]||path.join(__dirname,'../tools/scene-editor.html');
const binary=process.argv[3]&&path.resolve(process.argv[3]);
const url=pathToFileURL(path.resolve(chosen)).href;
const fixture={version:1,nodes:[
 {id:'Pai',local:{position:[0,0],rotation_degrees:90,scale:[2,3]}},
 {id:'Mover',parent:'Pai',local:{position:[8,-4]}},
 {id:'Colisor',local:{position:[80,40]},collider2d:{box:[-10,-5,20,10]}},
 {id:'Enquadre',local:{position:[112,80]}}
]};
const expectNear=(value,target,tol=1e-7)=>assert(Math.abs(value-target)<=tol,`${value} not near ${target}`);
const pm=[0,2,-3,0,0,0];
const geometry={nodes:[{id:'art'},{id:'self'}], world:new Map([['art',[0,1,-1,0,60,36]],['self',[1,0,0,1,60,36]]]),
 sprites:{art:{pivot:[1,1],frame_width:10,frame_height:8}},exclude:new Set(['self'])};
const rotated=math.buildGeometry('vertex',geometry);
assert(rotated.vertices.every(v=>v.id==='art'));
assert.deepEqual(math.findSnap('vertex',16,{position:[50.7,44.2],geometry:rotated,zoom:2}),{
 position:[53,45],world:[53,45],mode:'vertex',source:'sprite',target:'art'});
assert.equal(math.findSnap('surface',16,{position:[500,500],geometry:math.buildGeometry('surface',geometry),zoom:2}),null);
assert.deepEqual(math.findSnap('grid',16,{position:[14,-10.1],parent:pm}).position,[16,-32/3]);
assert.equal(math.findSnap('grid',16,{position:[7,8],parent:[0,0,0,0,0,0]}),null);
assert.equal(math.findSnap('grid',16,{position:[7,8],bypass:true}),null);

async function init(browser,touch=false){
 const context=await browser.newContext({viewport:touch?{width:390,height:844}:{width:1536,height:960},
                                         isMobile:touch, hasTouch:touch, acceptDownloads:true, offline:true});
 const page=await context.newPage(),errors=[];
 page.setDefaultTimeout(12000);
 page.on('pageerror',e=>errors.push(e.message));
 await page.goto(url);
 await page.locator('#file').setInputFiles({name:'snap.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(fixture))});
 await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('Importei 4 nós'));
 await page.locator('#mossrail-snap-mode').waitFor();
 return {context,page,errors};
}
async function pointer(p,context,target,{touch=false,alt=false,expect=null}={}){
 const canvas=p.locator('#canvas');
 await p.locator('#fit').click();
 await canvas.scrollIntoViewIfNeeded();
 const b=await canvas.boundingBox(),z=Math.max(.2,Math.min(2.5,(b.width-66)/(112+42),(b.height-66)/(80+42)));
 const map=([x,y])=>({x:b.x+b.width/2+(x-56)*z,y:b.y+b.height/2+(y-40)*z});
 const a=map([12,16]),c=map(target);
 if(touch){
  const driver=await context.newCDPSession(p);
  await driver.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[a]});
  await driver.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[c]});
  if(expect)await p.waitForFunction(mode=>document.querySelector('#mossrail-snap-hint').dataset.mode===mode,expect);
  await driver.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
  await driver.detach();
 }else{
  if(alt)await p.keyboard.down('Alt');
  await p.mouse.move(a.x,a.y);await p.mouse.down();await p.mouse.move(c.x,c.y,{steps:5});
  if(expect)await p.waitForFunction(mode=>document.querySelector('#mossrail-snap-hint').dataset.mode===mode,expect);
  await p.mouse.up();
  if(alt)await p.keyboard.up('Alt');
 }
 assert(await p.locator('#mossrail-snap-hint').isHidden(), 'guide must clear after release');
}
async function world(p){
 const event=p.waitForEvent('download');
 await p.locator('#export').click();
 const filename=await (await event).path();
 const scene=JSON.parse(await fs.readFile(filename,'utf8')),loc=scene.nodes.find(n=>n.id==='Mover').local.position;
 if(binary){
  const native=spawnSync(binary,['scene-graph','resolve',filename],{encoding:'utf8'});
  assert.equal(native.status,0,native.stderr);
  const w=JSON.parse(native.stdout).nodes.find(n=>n.id==='Mover').world;
  return {position:w.slice(4,6),local:loc};
 }
 return {position:[-3*loc[1],2*loc[0]],local:loc};
}
async function undo(page){await page.locator('#undo').click();assert.deepEqual((await world(page)).local,[8,-4])}
async function desktop(browser){
 const {context,page,errors}=await init(browser);
 const mode=page.locator('#mossrail-snap-mode');
 assert.equal(await mode.inputValue(),'off');
 await mode.selectOption('grid');
 await pointer(page,context,[26,29],{expect:'grid'});
 let moved=await world(page);
 expectNear(moved.position[0],32);expectNear(moved.position[1],32);expectNear(moved.local[1],-32/3);
 await undo(page);
 await pointer(page,context,[26,29],{alt:true});
 moved=await world(page);assert(moved.local.every(Number.isInteger));
 assert.notDeepEqual(moved.position,[32,32]);
 await undo(page);
 await mode.selectOption('vertex');
 await pointer(page,context,[69,34],{expect:'vertex'});
 moved=await world(page);
 expectNear(moved.position[0],70);expectNear(moved.position[1],35);
 await undo(page);
 await mode.selectOption('surface');
 await pointer(page,context,[82,32],{expect:'surface'});
 moved=await world(page);
 expectNear(moved.position[0],82,.4);expectNear(moved.position[1],35);
 await undo(page);
 await mode.selectOption('grid');
 const step=page.locator('#mossrail-snap-step');
 await step.fill('10');await step.blur();
 await pointer(page,context,[26,31],{expect:'grid'});
 moved=await world(page);
 expectNear(moved.position[0],30);expectNear(moved.position[1],30);
 assert.deepEqual(errors,[]);
 await context.close();
}
async function touch(browser){
 const {context,page,errors}=await init(browser,true);
 await page.locator('#mossrail-snap-mode').selectOption('grid');
 await pointer(page,context,[26,29],{touch:true,expect:'grid'});
 const moved=await world(page);
 expectNear(moved.position[0],32);expectNear(moved.position[1],32);
 await undo(page);assert.deepEqual(errors,[]);
 await context.close();
}
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM||undefined,args:['--no-sandbox','--disable-dev-shm-usage','--disable-gpu','--no-zygote']});
 try{await desktop(browser);await touch(browser)}finally{await browser.close()}
 console.log(JSON.stringify({grid:true,configurable_step:true,vertex:true,surface:true,world_transform:true,
                              transient_bypass:true,native_graph:!!binary,undo:true,touch_emulated:true}));
})().catch(e=>{console.error(e);process.exitCode=1});
