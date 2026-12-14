'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const path=require('node:path');
const {spawnSync}=require('node:child_process');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const ROOT=path.join(__dirname,'..');
const file=path.resolve(process.argv[2]||path.join(ROOT,'tools/scene-editor.html'));
const engine=process.argv[3]&&path.resolve(process.argv[3]);
const node=(p,id)=>p.locator('#tree [data-node="'+id+'"]');
const selected=p=>p.locator('#tree [aria-pressed=true]').evaluateAll(xs=>xs.map(x=>x.dataset.node));
const button=(p,id)=>p.locator('#mrss-'+id);
const fixture=png=>({version:1,nodes:[
 {id:'Raiz',local:{position:[-120,0]}},
 {id:'Luz',parent:'Raiz',local:{position:[20,20]}},
 {id:'Colisor',local:{position:[0,0]},collider2d:{box:[26,-6,24,12]}},
 {id:'Sprite',local:{position:[75,-10],rotation_degrees:30}},
 {id:'Ponto',local:{position:[130,60]}}
],visual:{sprites:{Sprite:{data:'data:image/png;base64,'+png,frame_width:48,frame_height:48,frames:1,fps:6,pivot:[24,24]}}}});
async function setup(browser,data,phone=false){
 const page=await browser.newPage({viewport:phone?{width:390,height:844}:{width:1440,height:960},
  ...(phone?{isMobile:true,hasTouch:true}:{}),offline:true,acceptDownloads:true});
 page.setDefaultTimeout(12000);
 const errors=[];page.on('pageerror',err=>errors.push(err.message));
 await page.goto(pathToFileURL(file).href);
 await page.locator('#file').setInputFiles({name:'selection.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(data))});
 await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('Importei 5 nós'));
 assert.equal(await page.locator('#mrss-by-type').count(),1,'selection module must be embedded in real editor');
 return [page,errors];
}
async function save(page){
 const download=page.waitForEvent('download');await page.locator('#export').click();
 const location=await (await download).path();
 const data=await fs.readFile(location);
 if(engine){const result=spawnSync(engine,['scene-graph','resolve',location],{encoding:'utf8',timeout:12000});
  assert.equal(result.status,0,result.stderr)}
 return data;
}
async function screen(page,x,y){
 const b=await page.locator('#canvas').boundingBox();
 const z=Math.max(.2,Math.min(2.5,(b.width-66)/292,(b.height-66)/112));
 return {x:b.x+b.width/2+(x-5)*z,y:b.y+b.height/2+(y-25)*z};
}
async function box(page,x1,y1,x2,y2,{merge=false,touch=false}={}){
 const canvas=page.locator('#canvas');
 if(touch)await canvas.scrollIntoViewIfNeeded();
 const a=await screen(page,x1,y1),b=await screen(page,x2,y2);
 if(touch){
  const cdp=await page.context().newCDPSession(page);
  try{
   await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[a]});
   await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[b]});
   await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
  }finally{await cdp.detach()}
 }else{
  if(merge)await page.keyboard.down('Shift');
  await page.mouse.move(a.x,a.y);await page.mouse.down();await page.mouse.move(b.x,b.y,{steps:5});await page.mouse.up();
  if(merge)await page.keyboard.up('Shift');
 }
}
async function hash(page){
 return page.locator('#canvas').evaluate(c=>{
  let h=2166136261;for(const byte of c.getContext('2d').getImageData(0,0,c.width,c.height).data)h=Math.imul(h^byte,16777619);
  return h>>>0;
 });
}
async function desktop(browser,data){
 const [p,errors]=await setup(browser,data);
 await p.waitForTimeout(180); // existing PNG decode repaints the same viewport
 await p.locator('#guide-art').click(); // isolate pixel proof from selection gizmos
 const baseline=await save(p);
 await button(p,'kind').selectOption('collider');await button(p,'by-type').click();
 assert.deepEqual(await selected(p),['Colisor']);
 await button(p,'kind').selectOption('sprite');await button(p,'by-type').click();
 assert.deepEqual(await selected(p),['Sprite']);
 const revealedCanvas=await hash(p);
 await button(p,'hide').click();
 assert.equal(await node(p,'Sprite').getAttribute('data-mrss-hidden'),'');
 const hiddenCanvas=await hash(p);
 assert.notEqual(hiddenCanvas,revealedCanvas,'hidden sprite must disappear from canvas');
 assert.deepEqual(await save(p),baseline);
 await button(p,'by-type').click();
 assert.deepEqual(await selected(p),[],'type selection ignores hidden sprite');
 await node(p,'Sprite').click();await button(p,'hide').click();
 assert.equal(await node(p,'Sprite').getAttribute('data-mrss-hidden'),null);
 assert.notEqual(await hash(p),hiddenCanvas,'revealing must repaint the viewport');

 await node(p,'Raiz').click();
 const fullCanvas=await hash(p);
 await button(p,'isolate').click();
 assert.equal(await node(p,'Sprite').getAttribute('data-mrss-outside'),'');
 assert.equal(await node(p,'Luz').getAttribute('data-mrss-outside'),null);
 const isolatedCanvas=await hash(p);
 assert.notEqual(isolatedCanvas,fullCanvas);
 assert.deepEqual(await save(p),baseline);
 await button(p,'isolate').click();
 assert.notEqual(await hash(p),isolatedCanvas,'leaving isolation must repaint the viewport');

 await button(p,'kind').selectOption('all');
 await button(p,'region').click();await box(p,28,-4,38,4);
 assert.deepEqual(await selected(p),['Colisor'],'region must hit collider extents, not just the distant pivot');
 await box(p,-126,-7,-115,7,{merge:true});
 assert.deepEqual(await selected(p),['Raiz','Colisor'],'Shift-drag adds to the existing region selection');
 await box(p,92,-10,99,-3);
 assert.deepEqual(await selected(p),['Sprite'],'region intersects the rotated sprite bounds away from its pivot');
 await p.keyboard.press('Escape');
 assert.equal(await button(p,'region').getAttribute('aria-pressed'),'false');

 await node(p,'Luz').click();await button(p,'lock').click();
 assert.equal(await node(p,'Luz').getAttribute('data-mrss-locked'),'');
 assert(await p.locator('#x').isDisabled());
 await p.locator('#x').evaluate(x=>{x.value=55;x.dispatchEvent(new Event('change',{bubbles:true}))});
 await p.waitForFunction(()=>document.querySelector('#status').textContent.includes('nó bloqueado'));
 assert.equal(await p.locator('#x').inputValue(),'20');
 await node(p,'Raiz').click();
 assert(await p.locator('#x').isDisabled(),'moving a parent must not move its locked child');
 await p.locator('#remove').evaluate(n=>{n.dispatchEvent(new MouseEvent('click',{bubbles:true}))});
 await p.waitForFunction(()=>document.querySelector('#status').textContent.includes('nó bloqueado'));
 assert.deepEqual(await save(p),baseline);

 await node(p,'Raiz').click();await button(p,'hide').click();
 assert.equal(await node(p,'Luz').getAttribute('data-mrss-hidden'),'');
 await button(p,'reset').click();
 assert.equal(await node(p,'Luz').getAttribute('data-mrss-locked'),'','clear visibility preserves editor locks');
 assert.equal(await node(p,'Luz').getAttribute('data-mrss-hidden'),null);
 await node(p,'Luz').click();await button(p,'lock').click();
 assert(!(await p.locator('#x').isDisabled()));
 await p.locator('#x').fill('26');await p.locator('#x').blur();
 const after=JSON.parse(await save(p));
 assert.equal(after.nodes.find(n=>n.id==='Luz').local.position[0],26);
 assert.deepEqual(errors,[]);
 await p.close();
}
async function mobile(browser,data){
 const [p,errors]=await setup(browser,data,true);
 await button(p,'region').tap();
 assert.equal(await button(p,'region').getAttribute('aria-pressed'),'true');
 assert((await button(p,'region').boundingBox()).height>=44);
 await box(p,27,-5,40,6,{touch:true});
 assert.deepEqual(await selected(p),['Colisor']);
 assert.deepEqual(errors,[]);
 await p.close();
}
(async()=>{
 const png=await fs.readFile(path.join(ROOT,'demos/scene-visual/moon-garden/limiar.png'),'base64');
 const data=fixture(png);
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM||undefined,timeout:15000,args:['--no-sandbox']});
 try{await desktop(browser,data);await mobile(browser,data)}
 finally{await browser.close()}
 console.log(JSON.stringify({desktop:true,touch_emulated:true,region_and_type:true,transformed_sprite_and_collider_bounds:true,
  actual_hide_and_isolate_pixels:true,locks_and_ancestor_guard:true,export_byte_identical:true,native_export:!!engine}));
})().catch(error=>{console.error(error);process.exitCode=1});
