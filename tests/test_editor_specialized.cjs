'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const cp=require('node:child_process');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'..');
const editor=path.join(root,'tools/scene-editor.html'),original=fs.readFileSync(editor);
const temp=fs.mkdtempSync(path.join(os.tmpdir(),'mossrail-specialized-browser-'));
function cliIn(work,...args){return cp.execFileSync(path.join(root,'mossrail'),['--workspace',work,...args],
 {cwd:root,timeout:20000,env:{...process.env,PYTHONDONTWRITEBYTECODE:'1',MESA_SHADER_CACHE_DISABLE:'true'}});}
const cli=(...args)=>cliIn(root,...args);
const raw=(name,content)=>{const p=path.join(temp,name);fs.writeFileSync(p,content);return p;};
const receipt=raw('data-table.json',cli('specialized','run','data-table','--sample'));
const graph=raw('render-graph.json',cli('specialized','run','render-graph-viewer','--sample'));
const cinema=raw('timeline.json',cli('specialized','run','cinematic-sequencer','--sample'));
const asset=path.join(root,'fixtures','balance-lab','baseline.json');
const malicious=JSON.parse(fs.readFileSync(receipt));
malicious.result.rows[0].id='<img src=x onerror=alert(1)>';
const injection=raw('injection.json',JSON.stringify(malicious));
async function profile(browser,name,options){
 const context=await browser.newContext({...options,acceptDownloads:true,offline:true});
 try{
  const page=await context.newPage(),errors=[],network=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(/^https?:/.test(r.url()))network.push(r.url());});
  await page.goto(pathToFileURL(editor).href);
  await page.locator('.file-menu summary').filter({hasText:'Ferramentas'}).first().click();
  await page.getByRole('button',{name:'Ferramentas especializadas',exact:true}).click();
  const dialog=page.getByRole('dialog',{name:'Ferramentas especializadas',exact:true});
  await dialog.waitFor();
  assert.equal(await page.locator('#mrex-tool option').count(),25);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth===innerWidth),true);
  const box=await dialog.boundingBox();
  assert.ok(box&&box.x>=0&&box.y>=0&&box.x+box.width<=options.viewport.width+.5&&box.y+box.height<=options.viewport.height+.5,box);
  await page.locator('#mrex-tool').selectOption('data-table');
  await page.locator('#mrex-receipt').setInputFiles(receipt);
  await page.locator('#mrex-table tbody tr').first().waitFor();
  assert.ok((await page.locator('#mrex-table tbody tr').count())===2);
  await page.locator('#mrex-receipt').setInputFiles(injection);
  await page.getByText('<img src=x onerror=alert(1)>',{exact:true}).waitFor();
  assert.equal(await page.locator('#mrex-table img').count(),0);
  await page.locator('#mrex-receipt').setInputFiles(receipt);
  await page.getByRole('checkbox',{name:'assalto auto_buy',exact:true}).waitFor();
  const input=page.locator('#mrex-job');
  const value=JSON.parse(await input.inputValue());
  const bad=structuredClone(value);bad.parameters.path='../escape';
  await input.fill(JSON.stringify(bad));await page.locator('#mrex-export-job').click();
  await page.getByText('Parâmetro inválido: path.',{exact:true}).waitFor();
  await input.fill(JSON.stringify(value));
  await page.getByRole('checkbox',{name:'assalto auto_buy',exact:true}).check();
  await page.getByText('Célula preparada para prévia. O original não foi alterado.',{exact:true}).waitFor();
  value.parameters.edit={id:'assalto',column:'auto_buy',value:true};
  value.parameters.expected_revision=JSON.parse(fs.readFileSync(receipt)).result.source_sha256;
  const [download]=await Promise.all([page.waitForEvent('download'),page.locator('#mrex-export-job').click()]);
  assert.equal(download.suggestedFilename(),'data-table.job.json');
  assert.deepEqual(JSON.parse(fs.readFileSync(await download.path())),value);
  const edited=fs.mkdtempSync(path.join(temp,'edited-'));
  fs.mkdirSync(path.join(edited,'fixtures','balance-lab'),{recursive:true});
  fs.copyFileSync(asset,path.join(edited,'fixtures','balance-lab','baseline.json'));
  fs.copyFileSync(await download.path(),path.join(edited,'data-table.job.json'));
  const revised=JSON.parse(cliIn(edited,'specialized','run','data-table','--job','data-table.job.json'));
  assert.equal(revised.result.preview.before,false);
  assert.equal(revised.result.preview.after,true);
  const editedReport=raw(name+'-edited.json',JSON.stringify(revised));
  await page.locator('#mrex-receipt').setInputFiles(editedReport);
  await page.getByText('Resultado carregado: data-table.',{exact:true}).waitFor();
  assert.equal(JSON.parse(fs.readFileSync(path.join(edited,'fixtures/balance-lab/baseline.json'))).strategies[0].auto_buy,false);
  await page.locator('#mrex-tool').selectOption('render-graph-viewer');
  await page.locator('#mrex-receipt').setInputFiles(graph);
  await page.getByText('courtyard → presentation',{exact:true}).waitFor();
  await page.locator('#mrex-tool').selectOption('cinematic-sequencer');
  await page.locator('#mrex-receipt').setInputFiles(cinema);
  const cursor=page.locator('#mrex-frame');
  await cursor.focus();await page.keyboard.press('End');
  await page.locator('#mrex-frame-detail').getByText(/"time_ms": 1000/).waitFor();
  await page.locator('#mrex-source').setInputFiles(asset);
  await page.locator('#mrex-draft').fill('{"copy":"alterada"}');
  const [draft]=await Promise.all([page.waitForEvent('download'),page.locator('#mrex-export-draft').click()]);
  assert.equal(draft.suggestedFilename(),'mossrail-rascunho.json');
  assert.deepEqual(JSON.parse(fs.readFileSync(await draft.path())),{copy:'alterada'});
  await page.locator('#mrex-close').click();
  assert.equal(await dialog.isVisible(),false);
  assert.deepEqual(network,[]);assert.deepEqual(errors,[]);
  console.log(name+': 25 ferramentas, leitura de tabela real, grafo de passes, job e rascunho exportados, conteúdo inerte e sem rede');
 }finally{await context.close();}
}
(async()=>{
 let browser;
 try{
  browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM||'/usr/bin/chromium',
   args:['--no-sandbox','--disable-dev-shm-usage']});
  await profile(browser,'desktop',{viewport:{width:1280,height:850}});
  await profile(browser,'mobile emulado',{viewport:{width:390,height:844},isMobile:true,hasTouch:true});
  assert.deepEqual(fs.readFileSync(editor),original);
 }finally{if(browser)await browser.close();fs.rmSync(temp,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
