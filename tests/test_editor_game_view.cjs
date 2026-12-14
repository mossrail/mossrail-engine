'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'..');
const editor=path.join(root,'tools/scene-editor.html');
const base=path.resolve(process.argv[2]||'');
const temp=fs.mkdtempSync(path.join(os.tmpdir(),'mossrail-game-test-'));
const wasmInput=fs.readFileSync(path.join(base,'index.html'),'utf8');
const bad=path.join(temp,'bad.html'),valid=path.join(temp,'valid.html');
fs.writeFileSync(bad,'<!doctype html><html><body>Invalid</body></html>');
fs.writeFileSync(valid,wasmInput.replace('</body>',"<script>parent.postMessage('bad-file-script','*');fetch('https://test.invalid/untrusted-script');</script></body>"));
const KEY='oficina-scene-editor-v1';
(async()=>{
 console.error('Game View: Chromium');
 const b=await chromium.launch({executablePath:process.env.CHROMIUM,timeout:20000,args:[
     '--no-sandbox','--disable-background-timer-throttling','--disable-renderer-backgrounding',
     '--disable-backgrounding-occluded-windows']});
 try{
  const page=await b.newPage({viewport:{width:1100,height:770},offline:true,acceptDownloads:true});
  page.setDefaultTimeout(12000);
  const network=[];
  page.on('request',r=>{if(/^https?:/.test(r.url()))network.push(r.url())});
  await page.addInitScript(()=>{
   globalThis.untrusted=0;
   addEventListener('message',e=>{if(e.data==='bad-file-script')globalThis.untrusted++});
  });
  await page.goto(pathToFileURL(editor).href,{timeout:15000});
  const dump=async()=>{
   const download=page.waitForEvent('download');
   await page.locator('#export').click();
   return JSON.parse(fs.readFileSync(await (await download).path(),'utf8'));
  };
  const original=await dump();
  await page.locator('#stage-game').click();
  await page.locator('#game-build-input').setInputFiles(bad);
  await page.getByText('O arquivo não contém um build WASM portátil da Mossrail.').waitFor();
  assert.equal(await page.locator('#mossrail-game-frame').count(),0);
  console.error('Game View: valid build');
  await page.locator('#game-build-input').setInputFiles(valid);
  const frame=page.frameLocator('#mossrail-game-frame');
  await frame.getByText('Motor pronto',{exact:true}).waitFor({timeout:15000});
  assert.equal(await page.locator('#mossrail-game-frame').getAttribute('sandbox'),'allow-scripts');
  const x=()=>frame.locator('body').evaluate(()=>OficinaPortable.state().entities[0].pivot[0]);
  const before=await x();
  await frame.locator('canvas').click();
  await page.keyboard.down('ArrowRight');
  await page.waitForTimeout(260);
  await page.keyboard.up('ArrowRight');
  assert((await x())>before);
  assert.equal(await page.evaluate('untrusted'),0);
  assert.deepEqual(network,[]);
  await page.locator('#game-reset').click();
  await frame.getByText('Motor pronto',{exact:true}).waitFor({timeout:15000});
  assert.equal(await x(),before);
  await page.locator('#stage-preview').click();
  assert.equal(await page.locator('#mossrail-game-frame').count(),0);
  assert.deepEqual(await dump(),original);
  console.error('Game View: recovery and compact layout');
  const state=()=>page.evaluate(key=>JSON.parse(localStorage.getItem(key)),KEY);
  await page.locator('#root').click();
  const once=(await state()).doc;
  await page.locator('#root').click();
  const twice=(await state()).doc;
  assert.equal(twice.nodes.length,once.nodes.length+1);
  const openHistory=async()=>{
    await page.getByText('Ferramentas',{exact:true}).click();
    await page.locator('#mossrail-history-entry').click();
  };
  await openHistory();
  assert((await page.locator('#mossrail-history-entries li').count())>=2);
  await page.locator('#mossrail-history-undo').click();assert.deepEqual((await state()).doc,once);
  await page.locator('#mossrail-history-redo').click();assert.deepEqual((await state()).doc,twice);
  await page.locator('#mossrail-history-recover').click();assert.deepEqual((await state()).doc,once);
  await page.locator('#mossrail-history-close').click();
  await page.locator('#undo').click();assert.deepEqual((await state()).doc,twice);
  const expected=await page.evaluate(key=>{
      const saved=JSON.parse(localStorage.getItem(key+':previous-valid-v1'));
      localStorage.setItem(key,'{interrupted');
      return saved.doc;
  },KEY);
  await page.reload({timeout:15000});
  await page.getByText('Cena recuperada do último backup válido.',{exact:true}).waitFor();
  assert.deepEqual((await state()).doc,expected);
  await page.close();
  const mobile=await b.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true,offline:true});
  mobile.setDefaultTimeout(12000);
  await mobile.goto(pathToFileURL(editor).href,{timeout:15000});
  await mobile.locator('#stage-game').tap();
  assert(await mobile.locator('#game-import').isVisible());
  assert(await mobile.evaluate('document.documentElement.scrollWidth===innerWidth'));
  await mobile.close();
  console.log(JSON.stringify({game_view:true,actual_wasm:true,isolated_payload:true,offline:true,
                              keyboard:true,reset:true,unchanged_scene:true,history:true,
                              undo_redo:true,manual_restore_reversible:true,automatic_corruption_recovery:true,
                              mobile_layout_emulated:true}));
 }finally{await b.close()}
})().catch(error=>{console.error(error);process.exitCode=1}).finally(()=>fs.rmSync(temp,{recursive:true,force:true}));
