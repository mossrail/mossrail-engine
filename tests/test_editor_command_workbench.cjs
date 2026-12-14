'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const os=require('node:os');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');

const root=path.resolve(__dirname,'..'),editor=process.argv[2]?path.resolve(process.argv[2]):path.join(root,'tools/scene-editor.html');
const source=fs.readFileSync(editor,'utf8');
const js=fs.readFileSync(path.join(root,'tools/editor-command-workbench.js'),'utf8');
const css=fs.readFileSync(path.join(root,'tools/editor-command-workbench.css'),'utf8');
const temp=fs.mkdtempSync(path.join(os.tmpdir(),'mossrail-command-workbench-'));
const injected=source.includes('/* Editor-only palette/terminal:')?editor:path.join(temp,'editor.html');
if(injected!==editor)fs.writeFileSync(injected,source.replace('</head>','<style>'+css+'</style></head>')
   .replace('</body>','<script>'+js+'</script></body>'));
const url=pathToFileURL(injected).href;
const profiles=[
 {name:'desktop',viewport:{width:1280,height:850}},
 {name:'telefone-retrato',viewport:{width:390,height:844},isMobile:true,hasTouch:true},
 {name:'telefone-paisagem',viewport:{width:844,height:390},isMobile:true,hasTouch:true},
];
async function check(browser,profile){
 const {name,...browserProfile}=profile;
 const context=await browser.newContext({...browserProfile,offline:true,acceptDownloads:true});
 try{
  const page=await context.newPage();page.setDefaultTimeout(10000);const errors=[],requests=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(/^https?:/.test(r.url()))requests.push(r.url())});
  await page.goto(url);
  const dialog=page.getByRole('dialog',{name:'Comandos da Mossrail'});
  assert.equal(await dialog.isVisible(),false);
  const tools=page.locator('.file-menu summary').filter({hasText:'Ferramentas'}).first();
  const byTouch=browserProfile.hasTouch===true;
  const use=loc=>byTouch?loc.tap():loc.click();
  await use(tools);
  await use(page.getByRole('button',{name:'Paleta e terminal'}));
  await dialog.waitFor();
  assert.equal(await page.evaluate(()=>document.activeElement.id),'mrcw-search');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth===innerWidth),true);
  const box=await dialog.boundingBox();
  assert.ok(box&&box.x>=-0.5&&box.y>=-0.5&&box.x+box.width<=profile.viewport.width+.5&&box.y+box.height<=profile.viewport.height+.5,box);
  const search=page.locator('#mrcw-search');
  await search.fill('desfazer');
  assert.equal(await page.locator('#mrcw-results button').count(),1);
  assert.equal(await page.locator('#mrcw-results button').isDisabled(),true);
  await search.fill('PREVIA');
  await search.press('ArrowDown');
  assert.equal(await page.evaluate(()=>document.activeElement.dataset.mrcwRoute),'preview');
  await page.keyboard.press('Enter');
  assert.equal(await page.locator('#stage-preview').getAttribute('aria-pressed'),'true');
  assert.match(await page.locator('#mrcw-feedback').textContent(),/prévia/i);
  await page.getByRole('tab',{name:'Paleta',exact:true}).focus();
  await page.keyboard.press('ArrowRight');
  assert.equal(await page.getByRole('tab',{name:'Terminal',exact:true}).getAttribute('aria-selected'),'true');
  assert.equal(await page.evaluate(()=>document.activeElement.id),'mrcw-terminal-tab');
  await use(page.getByRole('tab',{name:'Terminal',exact:true}));
  const command=page.locator('#mrcw-input'),log=page.locator('#mrcw-log');
  assert.equal(await page.evaluate(()=>document.activeElement.id),'mrcw-input');
  const type=async value=>{await command.fill(value);await command.press('Enter')};
  await type('help');
  assert.match(await log.innerText(),/Permitidos: scene, preview/);
  await type('console');
  assert.equal(await page.locator('#project-console').isVisible(),true);
  await type('<b id=qa-injected>não</b>');
  assert.equal(await log.locator('b').count(),0);
  assert.match(await log.innerText(),/Sintaxe inválida/);
  await type('cem');
  assert.match(await log.innerText(),/Comando não reconhecido/);
  await type('scene');
  assert.equal(await page.locator('#stage-scene').getAttribute('aria-pressed'),'true');
  const saved=page.waitForEvent('download');
  await type('export');
  const download=await saved, payload=JSON.parse(fs.readFileSync(await download.path(),'utf8'));
  assert.equal(payload.version,1);assert.ok(payload.nodes.length>0);
  await type('clear');assert.equal(await log.textContent(),'');
  await page.keyboard.press('Escape');
  assert.equal(await dialog.isVisible(),false);
  assert.equal(await tools.evaluate(el=>document.activeElement===el),true);
  await page.locator('#stage-scene').focus();
  await page.keyboard.press('Control+Shift+P');
  await dialog.waitFor();
  await use(page.getByRole('button',{name:'Fechar comandos',exact:true}));
  assert.equal(await page.evaluate(()=>document.activeElement.id),'stage-scene');
  assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
  console.log(name+': menu/atalho, busca, foco, scene/preview, terminal, export e rejeição passaram');
 } finally {await context.close()}
}
(async()=>{
 let browser;
 try{
  browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM||undefined,args:['--no-sandbox']});
  for(const profile of profiles)await check(browser,profile);
  assert.equal(fs.readFileSync(editor,'utf8'),source);
 }finally{
  if(browser)await browser.close();
  fs.rmSync(temp,{recursive:true,force:true});
 }
})().catch(error=>{console.error(error);process.exitCode=1});
