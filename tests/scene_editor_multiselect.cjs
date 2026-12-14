'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const path=require('node:path');
const {spawnSync}=require('node:child_process');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const file=process.argv[2] || path.join(__dirname,'../tools/scene-editor.html');
const engine=process.argv[3] && path.resolve(process.argv[3]);
const fixture={version:1,nodes:[
 {id:'A',local:{position:[0,10]}},
 {id:'Filha',parent:'A',local:{position:[6,9]}},
 {id:'B',local:{position:[30,20]},collider2d:{box:[0,0,4,4]}},
 {id:'Destino',local:{position:[80,50]}},
 {id:'Outro',local:{position:[115,8]}},
]};
const node=(p,id)=>p.locator('#tree [data-node="'+id+'"]');
const picked=p=>p.locator('#tree [aria-pressed="true"]').evaluateAll(xs=>xs.map(x=>x.dataset.node));
const change=async(p,id,newValue)=>{await p.locator('#'+id).fill(String(newValue));await p.locator('#'+id).blur()};
const value=(p,id)=>p.locator('#'+id).inputValue();
async function imported(p){
 await p.locator('#file').setInputFiles({name:'grupo.json',mimeType:'application/json',
                                        buffer:Buffer.from(JSON.stringify(fixture))});
 await p.waitForFunction(()=>document.querySelector('#status').textContent==='Importei 5 nós de grupo.json.');
}
async function save(p){
 const download=p.waitForEvent('download');await p.locator('#export').click();
 const filename=await (await download).path();
 const out=JSON.parse(await fs.readFile(filename,'utf8'));
 if(engine){
  const native=spawnSync(engine,['scene-graph','resolve',filename],{encoding:'utf8'});
  assert.equal(native.status,0,native.stderr);
 }
 return Object.fromEntries(out.nodes.map(n=>[n.id,n]));
}
async function desktop(browser){
 const page=await browser.newPage({viewport:{width:1440,height:910},acceptDownloads:true,offline:true});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(pathToFileURL(path.resolve(file)).href);
 await imported(page);
 await node(page,'A').click();
 await node(page,'B').click({modifiers:['Control']});
 assert.deepEqual(await picked(page),['A','B']);
 assert.equal(await value(page,'id'),'B');
 assert(await page.locator('#id').isDisabled());
 assert.equal(await value(page,'x'),'');
 assert.equal(await page.locator('#x').getAttribute('placeholder'),'Valores diferentes');
 await change(page,'x',42);
 let doc=await save(page);
 assert.equal(doc.A.local.position[0],42);
 assert.equal(doc.B.local.position[0],42);
 assert.equal(doc.Filha.local.position[0],6);
 await page.locator('#undo').click();
 assert.deepEqual(await picked(page),['A','B']);
 assert.equal(await value(page,'x'),'');
 doc=await save(page);
 assert.equal(doc.A.local.position[0],0);
 assert.equal(doc.B.local.position[0],30);
 await page.locator('#redo').click();
 assert.equal(await value(page,'x'),'42');

 await change(page,'sx',0);
 await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('colisor 2D degenerado'));
 doc=await save(page);
 assert.equal(doc.A.local.scale[0],1);
 assert.equal(doc.B.local.scale[0],1);
 await page.locator('#undo').click(); // invalid transaction must not create a history entry
 assert.equal(await value(page,'x'),'');
 await page.locator('#redo').click();
 assert.equal(await value(page,'x'),'42');

 await node(page,'A').click();
 await node(page,'B').click({modifiers:['Shift']});
 assert.deepEqual(await picked(page),['A','Filha','B']);
 assert.equal(await page.locator('#parent').evaluate(e=>Array.from(e.options).some(o=>o.value==='Filha')),false);
 await node(page,'A').dragTo(node(page,'Destino'));
 await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('Vínculos atualizados em conjunto'));
 doc=await save(page);
 assert.equal(doc.A.parent,'Destino');
 assert.equal(doc.B.parent,'Destino');
 assert.equal(doc.Filha.parent,'A');
 assert.equal(doc.B.local.position[0],42);
 await node(page,'Destino').click();
 await node(page,'Destino').dragTo(node(page,'Filha'));
 await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('Vínculo recusado'));
 doc=await save(page);
 assert.equal(doc.Destino.parent,null);
 await page.locator('#undo').click(); // one undo restores both parent links and selections
 assert.deepEqual(await picked(page),['A','Filha','B']);
 doc=await save(page);
 assert.equal(doc.A.parent,null);
 assert.equal(doc.B.parent,null);
 assert.equal(doc.Filha.parent,'A');
 await node(page,'Filha').click({button:'right'});
 assert(await page.locator('#node-context').isVisible());
 await page.locator('#node-context-only').click();
 assert.deepEqual(await picked(page),['Filha']);
 await node(page,'Filha').press('Shift+F10');
 assert(await page.locator('#node-context').isVisible());
 await page.keyboard.press('Escape');
 assert(await page.locator('#node-context').isHidden());
 assert.deepEqual(errors,[]);
 await page.close();
}
async function touch(browser){
 const page=await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true,acceptDownloads:true,offline:true});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(pathToFileURL(path.resolve(file)).href);
 await imported(page);
 await page.locator('#select-multiple').tap();
 assert.equal(await page.locator('#select-multiple').getAttribute('aria-pressed'),'true');
 await node(page,'B').tap();
 assert.deepEqual(await picked(page),['A','B']);
 await change(page,'rotation',23);
 await page.reload();
 assert.deepEqual(await picked(page),['A','B']);
 assert.equal(await value(page,'rotation'),'23');
 await page.locator('#parent').selectOption('Destino');
 const doc=await save(page);
 assert.equal(doc.A.parent,'Destino');
 assert.equal(doc.B.parent,'Destino');
 assert.equal(doc.Filha.parent,'A');
 assert.deepEqual(errors,[]);
 await page.close();
}
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM||undefined,args:['--no-sandbox']});
 try{await desktop(browser);await touch(browser)}
 finally{await browser.close()}
 console.log(JSON.stringify({ctrl_shift:true,touch:true,mixed_values:true,atomic_commit_and_undo:true,
                             collider_rejection:true,hierarchy_drag:true,cycle_rejected:true,context_keyboard:true}));
})().catch(e=>{console.error(e);process.exitCode=1});
