'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs/promises'),path=require('node:path'),os=require('node:os');
const {pathToFileURL}=require('node:url');
const {spawnSync}=require('node:child_process');
const {chromium}=require('playwright');
const math=require('../tools/editor-scene-space.js');
const home=path.resolve(__dirname,'..'),ex=path.resolve(process.argv[2]||path.join(home,'tools/scene-space-editor.html'));
const engine=path.resolve(process.argv[3]||path.join(home,'build/engine'));
const spaceFile=path.join(home,'fixtures/workshop/scene-space-terrace.json');
const staticFile=path.join(home,'fixtures/workshop/scene-space-maquette.json');
const id=(page,name)=>page.locator('#mr-space-'+name);
const input=(p,k,v)=>id(p,k).fill(String(v));
const record=(p,key)=>p.locator('#mr-space-list [data-node="'+key+'"]');
const by=(xs,id)=>xs.find(x=>x.id===id);
async function file(page,filename){
 await id(page,'file').setInputFiles(filename);
 await page.waitForFunction(name=>document.querySelector('#mr-space-status').textContent==='Abri '+name+'.',path.basename(filename));
}
async function exportTo(page,filename){
 const wait=page.waitForEvent('download');await id(page,'export').click();
 await (await wait).saveAs(filename);
 return JSON.parse(await fs.readFile(filename,'utf8'));
}
function native(args,options={}){
 const result=spawnSync(engine,args,{encoding:'utf8',timeout:20000,...options});
 assert.equal(result.status,0,result.stderr||result.error);
 return result.stdout;
}
(async()=>{
 const dir=await fs.mkdtemp(path.join(os.tmpdir(),'mossrail-space-edit-'));
 let browser;
 try{
  const source=JSON.parse(await fs.readFile(spaceFile,'utf8'));
  const maquette=JSON.parse(await fs.readFile(staticFile,'utf8'));
  assert.throws(()=>math.transformed(source,'space3d','spawn',[2.5,1,.5],null),/caixa sólida/);
  assert.throws(()=>math.transformed(source,'space3d','box-1',[99,1,0],[4,2,1]),/fora do limite/);
  assert.throws(()=>math.transformed(source,'space3d','box-1',[2,1,0],[1,2,1],5),/alinhadas aos eixos/);
  browser=await chromium.launch({executablePath:process.env.CHROMIUM||undefined,args:['--no-sandbox','--disable-dev-shm-usage','--disable-gpu','--no-zygote']});
  const p=await browser.newPage({viewport:{width:1366,height:860},offline:true,acceptDownloads:true});
  const errors=[],network=[];p.on('pageerror',e=>errors.push(String(e)));p.on('request',r=>{if(/^https?:/.test(r.url()))network.push(r.url())});
  await p.goto(pathToFileURL(ex).href);
  await file(p,spaceFile);
  assert.match(await id(p,'mode').textContent(),/Space3D · 5/);
  await id(p,'fit').click();
  const hit=await id(p,'canvas').evaluate(c=>({w:c.clientWidth,h:c.clientHeight}));
  const project=math.camera({yaw:34,pitch:28,projection:'orthographic',center:[0,.75,0],
   scale:Math.min(hit.w,hit.h)*.65/12,distance:36},hit.w,hit.h).project;
  const [cx,cy]=project([2.5,1,.5]),box=await id(p,'canvas').boundingBox();
  await p.mouse.click(box.x+cx,box.y+cy);
  assert.equal(await id(p,'selection').textContent(),'Poste');
  await id(p,'projection').selectOption('perspective');
  await id(p,'turn-right').click();
  await input(p,'x',4);await input(p,'w',2);await id(p,'apply').click();
  assert.match(await id(p,'status').textContent(),/aplicada a Poste/);
  await record(p,'spawn').click();
  for(const [k,val] of [['x',4],['y',1],['z',.5]])await input(p,k,val);
  await id(p,'apply').click();
  assert.match(await id(p,'status').textContent(),/caixa sólida/);
  const undoPath=path.join(dir,'undo.json');
  await id(p,'undo').click();
  let undo=await exportTo(p,undoPath);
  assert.deepEqual(undo,source);
  await id(p,'redo').click();
  await record(p,'sprite-0').click();
  await input(p,'z',3);
  await id(p,'apply').click();
  const output=path.join(dir,'space-export.json');
  const edited=await exportTo(p,output);
  assert.deepEqual(by(edited.boxes,'Poste').min,[3,0,0]);
  assert.deepEqual(by(edited.boxes,'Poste').max,[5,2,1]);
  assert.deepEqual(edited.sprites,[{...source.sprites[0],at:[-2.5,0,3]}]);
  assert.deepEqual(edited.camera,source.camera);
  assert.deepEqual(edited.player,source.player);
  await fs.copyFile(path.join(home,'fixtures/workshop/paper.png'),path.join(dir,'paper.png'));
  const session=native(['workshop','session3d','--in',output],
   {input:'{"action":"idle"}\n{"end":true}\n'}).split('\n').filter(Boolean).map(JSON.parse);
  assert.equal(session[0].dimension,3);
  assert.equal(session[1].ok,true);
  assert(session[1].state.position.every(v=>Math.abs(v)<1e-6));
  assert.equal(Buffer.from(session[1].indexed_frame,'base64').length,320*180);
  const movement=filename=>native(['workshop','session3d','--in',filename],
    {input:'{"action":"e","ticks":60}\n{"end":true}\n'}).split('\n').filter(Boolean).map(JSON.parse)[1].state;
  const beforeCollision=movement(spaceFile),afterCollision=movement(output);
  assert(beforeCollision.hits.some(h=>h.box==='Poste'&&h.axis===0), JSON.stringify(beforeCollision));
  assert(afterCollision.hits.some(h=>h.box==='Poste'&&h.axis===0), JSON.stringify(afterCollision));
  assert(Math.abs(beforeCollision.position[0]-1.7)<.00001);
  assert(Math.abs(afterCollision.position[0]-2.7)<.00001);


  await file(p,staticFile);
  assert.match(await id(p,'mode').textContent(),/Maquete · 3/);
  await record(p,'mesh-0').click();
  await input(p,'x',1);await input(p,'rotation',90);await id(p,'apply').click();
  assert.match(await id(p,'status').textContent(),/aplicada a Malha/);
  await record(p,'anchor-Ancoragem').click();
  await input(p,'y',2.5);await id(p,'apply').click();
  const maquetteOut=path.join(dir,'maquette-export.json');
  const m=await exportTo(p,maquetteOut);
  assert.deepEqual(m.views,maquette.views);
  assert.notDeepEqual(m.meshes[0].vertices,maquette.meshes[0].vertices);
  assert.deepEqual(m.meshes[0].triangles,maquette.meshes[0].triangles);
  assert.deepEqual(m.anchors.Ancoragem,[0,2.5,0]);
  const report=JSON.parse(native(['workshop','maquette','--in',maquetteOut,'--out',path.join(dir,'render')]));
  assert.equal(report.triangles,16);
  assert(report.views.every(v=>v.pixels>0&&v.anchors.Ancoragem));
  assert.deepEqual(errors,[]);assert.deepEqual(network,[]);
  await p.close();
  const mobile=await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true,offline:true});
  await mobile.goto(pathToFileURL(ex).href);await file(mobile,spaceFile);
  await record(mobile,'box-1').tap();
  assert.equal(await id(mobile,'selection').textContent(),'Poste');
  assert(await mobile.evaluate('document.documentElement.scrollWidth===innerWidth'));
  await mobile.close();
  console.log(JSON.stringify({space3d:true,maquette:true,actual_canvas_pick:true,orbital_projection:true,
    local_undo:true,negative_spawn_overlap:true,billboard_native:true,native_indexed_pixels:57600,native_maquette_triangles:16,
    native_collision_x:[beforeCollision.position[0],afterCollision.position[0]],
    touch_emulated:true,no_network:true}));
 }finally{if(browser)await browser.close();await fs.rm(dir,{recursive:true,force:true})}
})().catch(e=>{console.error(e);process.exitCode=1});
