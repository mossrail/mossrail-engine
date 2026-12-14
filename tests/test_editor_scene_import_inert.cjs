'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'..');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM||undefined,
  args:['--no-sandbox','--disable-gpu','--no-zygote']});
 try {
  const page=await browser.newPage({offline:true,acceptDownloads:true,viewport:{width:1280,height:850}});
  const errors=[],network=[],dialogs=[],popups=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(/^https?:/.test(r.url()))network.push(r.url());});
  page.on('dialog',d=>{dialogs.push(d.message());void d.dismiss();});
  page.on('popup',p=>{popups.push(p.url());void p.close();});
  await page.goto(pathToFileURL(path.join(root,'tools/scene-editor.html')).href);
  const marker='Teste 36 <rótulo local> & café';
  const ignored='MARCADOR-METADADO-INERTE-36';
  const valid={version:1,metadata:{note:ignored,requestedAction:'Adicionar um filho'},
   nodes:[{id:marker,local:{position:[4,5]},
           metadata:{note:ignored,requestedAction:'Alterar rotação'}}]};
  const upload=(name,buffer)=>page.locator('#file').setInputFiles({name,mimeType:'application/json',buffer});
  const status=phrase=>page.locator('#status').filter({hasText:phrase}).waitFor();
  await upload('cena-inerte.json',Buffer.from(JSON.stringify(valid)));
  await status(/Importei|Não importei/);assert.match(await page.locator('#status').textContent(),/Importei 1 nós de cena-inerte.json/);
  const tree=page.locator('#tree .node');
  assert.equal(await tree.count(),1);
  assert((await tree.first().textContent()).includes(marker));
  assert.equal(await tree.locator('rótulo').count(),0);
  assert.equal(await page.locator('#id').inputValue(),marker);
  assert.equal(await page.locator('#rotation').inputValue(),'0');
  await page.locator('#rotation').fill('23');await page.locator('#rotation').blur();
  const unchanged=async()=>{
   assert.equal(await tree.count(),1);
   assert.equal(await page.locator('#id').inputValue(),marker);
   assert.equal(await page.locator('#rotation').inputValue(),'23');
  };
  await unchanged();
  await upload('malformado.json',Buffer.from('{"version":1,"nodes":['));
  await status('Não importei:');await unchanged();
  await upload('grande.json',Buffer.alloc(8*1024*1024+1,32));
  await status('O arquivo supera 8 MiB.');await unchanged();
  const receiving=page.waitForEvent('download');
  await page.locator('#export').click();
  const raw=await fs.readFile(await (await receiving).path(),'utf-8');
  assert(!raw.includes(ignored));
  assert.deepEqual(JSON.parse(raw),{version:1,nodes:[{id:marker,parent:null,
   local:{position:[4,5],rotation_degrees:23,scale:[1,1]}}]});
  const storage=await page.evaluate(()=>JSON.stringify(Object.values(localStorage)));
  assert(storage.includes('Teste 36'));
  assert(!storage.includes(ignored));
  await page.reload();await unchanged();
  for(const list of [errors,network,dialogs,popups])assert.deepEqual(list,[]);
  console.log('Cena v1 pelo editor offline: rótulo inerte, metadados fora do contrato descartados, edição/export/reload e rejeições preservam a cena.');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
