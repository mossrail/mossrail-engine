'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),{spawnSync}=require('node:child_process'),{createHash}=require('node:crypto');
const {chromium}=require('playwright');
const {Studio}=require('../tools/creative-studio/core.js');
const root=path.resolve(__dirname,'..'),tools=path.join(root,'tools/creative-studio'),fixture=path.join(root,'fixtures/studio-grade/creative-core');
const base=path.join(fixture,'ronda-document.json'),ops=path.join(fixture,'ronda-edits.json');
const hash=x=>createHash('sha256').update(x).digest('hex');
(async()=>{
const m=new Studio(JSON.parse(fs.readFileSync(base)));
const initial=m.evaluate();assert.deepEqual(initial.stats.calculated,['actor-layer','plane','badge-layer','badge-place','comp']);
const next=m.evaluate();assert.deepEqual(next.stats.calculated,[]);
const edit={op:'pixel',doc:'actor',x:0,y:0,rgba:[67,227,205,255]};
const old=m.serialized();
assert.throws(()=>m.transact([edit,{op:'field',doc:'scene',node:'plane',key:'in',value:'comp'}]),/cycle/);
assert.equal(m.serialized(),old);
m.transact([edit]);
const delta=m.evaluate();assert.deepEqual(delta.stats.calculated,['actor-layer','plane','comp']);
assert.deepEqual(delta.stats.reused,['badge-layer','badge-place']);
m.undo();assert.equal(m.serialized(),old);
m.redo();assert.deepEqual(m.evaluate().rgba,delta.rgba);
for(let i=1;i<9;i++)m.transact([{...edit,x:i}]);
assert(m.snapshots.has(8));const snap=m.snapshots.get(8);
m.restoreSnapshot(8);assert.equal(m.serialized(),snap);m.redo();assert.notEqual(m.serialized(),snap);

const cli=spawnSync(process.execPath,[path.join(tools,'cli.cjs'),base,ops],{encoding:'utf8',timeout:10000});
assert.equal(cli.status,0,cli.stderr);const target=JSON.parse(cli.stdout);
const browser=await chromium.launch({...(process.env.MOSSRAIL_CHROMIUM?{executablePath:process.env.MOSSRAIL_CHROMIUM}:{}),
  headless:true,args:['--no-sandbox','--disable-dev-shm-usage','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader']});
try{
  const page=await browser.newPage({viewport:{width:768,height:680}});
  await page.route('http://mossrail.test/**',route=>{
    const file=new URL(route.request().url()).pathname.substring(1);
    if(!['core-editor.html','core.js','core-editor.js','gpu.js'].includes(file))return route.abort();
    return route.fulfill({path:path.join(tools,file),contentType:file.endsWith('.js')?'application/javascript':'text/html'});
  });
  await page.route(url=>url.hostname!=='mossrail.test',route=>route.abort());
  await page.goto('http://mossrail.test/core-editor.html');
  await page.locator('#open').setInputFiles(base);
  await page.getByRole('status').filter({hasText:'Prévia pronta'}).waitFor();
  const hybrid=await page.evaluate(()=>mossDocumentPreview());
  await page.locator('#workspace').selectOption('2d');
  const flat=await page.evaluate(()=>mossDocumentPreview());
  assert.equal(flat.width,14);assert.equal(flat.height,30);
  await page.getByRole('button',{name:'Aplicar pixel'}).click();
  await page.locator('#workspace').selectOption('3d');
  const spatial=await page.evaluate(()=>mossDocumentPreview());
  assert.equal(spatial.width,64);assert.notDeepEqual(spatial.rgba,hybrid.rgba);
  await page.locator('#workspace').selectOption('hybrid');
  await page.getByRole('button',{name:'Desfazer',exact:true}).click();
  await page.getByRole('button',{name:'Refazer',exact:true}).click();
  const out=await page.evaluate(()=>mossDocumentPreview());
  assert.equal(out.state,target.state);
  assert.deepEqual(out.rgba,target.rgba);assert.deepEqual(out.visible,out.rgba);
  const gpu=await page.evaluate(()=>mossDocumentGpu());
  assert(gpu.available,'Headless WebGL2 is required for GPU parity evidence.');
  assert.deepEqual(gpu.rgba,out.rgba);
  const result={verified:true,workspaces:['2d','3d','hybrid'],state_sha256:hash(out.state),
    cpu_gui_rgba_sha256:hash(Buffer.from(out.rgba)),webgl_rgba_sha256:hash(Buffer.from(gpu.rgba)),
    webgl_renderer:gpu.renderer,dirty_nodes:delta.stats.calculated,cached_nodes:delta.stats.reused,
    invalid_batch_atomic:true,undo_redo_snapshot:true};
  if(process.argv[2]){
    const outdir=path.resolve(process.argv[2]);fs.mkdirSync(outdir,{recursive:true});
    fs.writeFileSync(path.join(outdir,'document.json'),out.state+'\n');
    fs.writeFileSync(path.join(outdir,'preview.png'),Buffer.from(await page.evaluate(()=>document.querySelector('canvas').toDataURL('image/png').split(',')[1]),'base64'));
  }
  console.log(JSON.stringify(result));
}finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
