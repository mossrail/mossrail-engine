'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const path=require('node:path');
const os=require('node:os');
const {spawnSync}=require('node:child_process');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const url=pathToFileURL(path.join(__dirname,'../tools/scene-editor.html')).href;
const engine=process.argv[2] ? path.resolve(process.argv[2]):null;
const original={version:1,nodes:[
 {id:'Filha',parent:'Raiz',local:{position:[4,5]}},
 {id:'Raiz',local:{position:[10,20],rotation_degrees:90,scale:[2,3]}}
]};
const pressed=async(p,name)=>p.getByRole('button',{name,exact:true}).click();
const val=(p,id)=>p.locator('#'+id).inputValue();
async function changed(p,id,value){
 await p.locator('#'+id).fill(String(value));await p.locator('#'+id).blur();
}
async function loadFixture(page,doc,name='cena.json'){
 await page.locator('#file').setInputFiles({name,mimeType:'application/json',buffer:Buffer.from(JSON.stringify(doc))});
}
async function check(label,mobile,browser,tmp){
 const context=await browser.newContext({viewport:mobile?{width:390,height:844}:{width:1280,height:850},isMobile:mobile,hasTouch:mobile,acceptDownloads:true});
 const page=await context.newPage(),errors=[],requests=[];page.on('pageerror',e=>errors.push(e.message));
 page.on('request',r=>{if(r.url().startsWith('http'))requests.push(r.url())});
 await page.goto(url);await page.locator('#tree .node').first().waitFor();
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
 assert.equal(await val(page,'id'),'Viga');assert.equal(await page.locator('#tree .node').count(),5);
 await pressed(page,'+ Filho');assert.equal(await val(page,'parent'),'Viga');
 await changed(page,'id','Lanterna');assert.equal(await val(page,'id'),'Lanterna');
 await changed(page,'rotation',23);assert.equal(await val(page,'rotation'),'23');
 await pressed(page,'Desfazer');assert.equal(await val(page,'rotation'),'0');
 await pressed(page,'Refazer');assert.equal(await val(page,'rotation'),'23');
 await page.locator('#parent').selectOption('Estação');assert.equal(await val(page,'parent'),'Estação');
 await page.locator('#filter').fill('Lanterna');assert.equal(await page.locator('#tree .node').count(),1);
 await page.locator('#filter').fill('');
 await pressed(page,'Excluir nó');assert.equal(await page.locator('#tree .node').count(),5);
 await pressed(page,'Desfazer');assert.equal(await page.locator('#tree .node').count(),6);
 await loadFixture(page,original);await page.getByText('Importei 2 nós de cena.json.',{exact:true}).waitFor();
 assert.equal(await val(page,'id'),'Filha');
 assert.match(await page.locator('#world').innerText(),/-5\]\n\[2  0  28\]/);
 // Drag under a rotated, non-uniformly scaled parent. 25 screen px right at
 // 250% zoom is 10 world px, or roughly -3.33 local Y, rounded to -3.
 const box=await page.locator('#canvas').boundingBox();
 const x=box.x+box.width/2-18.75, y=box.y+box.height/2+10;
 if(mobile){
   const cdp=await context.newCDPSession(page);
   await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x,y}]});
   await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:x+25,y}]});
   await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
 }else{
   await page.mouse.move(x,y);await page.mouse.down();await page.mouse.move(x+25,y,{steps:4});await page.mouse.up();
 }
 assert.equal(await val(page,'x'),'4');assert.equal(await val(page,'y'),'2');
 await pressed(page,'Desfazer');assert.equal(await val(page,'y'),'5');
 await pressed(page,'Refazer');assert.equal(await val(page,'y'),'2');
 await loadFixture(page,{version:1,nodes:[{id:'a',parent:'b'},{id:'b',parent:'a'}]},'ciclo.json');
 await page.locator('#status').filter({hasText:/Não importei: Há um ciclo/}).waitFor();
 assert.equal(await val(page,'y'),'2');
 const download=page.waitForEvent('download');await pressed(page,'Exportar');
 const file=path.join(tmp,label+'.json');await (await download).saveAs(file);
 const out=JSON.parse(await fs.readFile(file,'utf8'));
 assert.deepEqual(out.nodes[0],{id:'Filha',parent:'Raiz',local:{position:[4,2],rotation_degrees:0,scale:[1,1]}});
 if(engine){
   const s=spawnSync(engine,['scene-graph','resolve',file],{encoding:'utf8'});
   assert.equal(s.status,0,s.stderr);const {world}=JSON.parse(s.stdout).nodes[0];
   assert(Math.abs(world[4]-4)<1e-9&&Math.abs(world[5]-28)<1e-9,JSON.stringify(world));
 }
 await page.reload();assert.equal(await val(page,'y'),'2');assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
 await context.close();
 console.log(label+': tree, transform, reparent, undo/redo, drag, invalid import, reload and real JSON export passed');
}
(async()=>{
 const tmp=await fs.mkdtemp(path.join(os.tmpdir(),'oficina-scene-editor-'));
 let browser;
 try{
  browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM||undefined,args:['--no-sandbox']});
  await check('desktop',false,browser,tmp);await check('phone-390x844',true,browser,tmp);
 }finally{if(browser)await browser.close();await fs.rm(tmp,{recursive:true,force:true})}
})().catch(e=>{console.error(e);process.exitCode=1});
