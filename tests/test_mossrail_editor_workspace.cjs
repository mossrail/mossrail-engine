/* Exercise real editor UI from the single-file build or a sandboxed embed. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'..');

async function main(){
 const temp=fs.mkdtempSync(path.join(os.tmpdir(),'mossrail-editor-workspace-'));
 const target=path.join(temp,'editor.html');
 const editor=fs.readFileSync(path.join(root,'tools/scene-editor.html'),'utf8');
 const css=fs.readFileSync(path.join(root,'tools/editor-workspace.css'),'utf8');
 const js=fs.readFileSync(path.join(root,'tools/editor-workspace.js'),'utf8');
 const integrated=editor.includes("mossrail-editor-workspaces-v1");
 fs.writeFileSync(target,integrated?editor:editor.replace('</head>',()=>'<style>'+css+'</style></head>')
       .replace('</body>',()=>'<script>'+js+'</script></body>'));
 const bin=process.env.OFICINA_CHROMIUM||process.env.CHROMIUM||
       (fs.existsSync('/tmp/oficina-editor-chromium/chromium')?'/tmp/oficina-editor-chromium/chromium':undefined);
 const open=async page=>{
   await page.getByText('Ferramentas',{exact:true}).click();
   await page.locator('#mr-ws-open').click();
   await page.locator('#mr-ws-dialog').waitFor({state:'visible'});
 };
 const close=async page=>{
   await page.locator('#mr-ws-dialog').getByRole('button',{name:'Fechar',exact:true}).click();
   await page.locator('#mr-ws-dialog').waitFor({state:'hidden'});
 };
 let browser;
 try{
   browser=await chromium.launch({executablePath:bin,args:['--no-sandbox']});
   const context=await browser.newContext({viewport:{width:1350,height:850}});
   const page=await context.newPage(), errors=[];
   page.on('pageerror',e=>errors.push(String(e)));
   const mainURL=pathToFileURL(target).href;
   await page.goto(mainURL);
   assert.equal(await page.locator('.columns').getAttribute('data-mr-dock-custom'),null);
   assert.equal(await page.locator('#mr-ws-overlay section').count(),0);
   const geometry=async (node,view=page)=>await view.locator(node).boundingBox();
   const orig=async()=>assert((await geometry('#hierarchy')).x < (await geometry('#palco')).x &&
          (await geometry('#palco')).x < (await geometry('#inspector')).x);
   await orig();
   // Keep live canvas and form identities, including input handlers.
   await page.evaluate(()=>{window.__original=[document.querySelector('#canvas'),document.querySelector('#x')];});
   await open(page);
   await page.locator('#mr-ws-place-hierarchy').selectOption('right');
   await page.locator('#mr-ws-place-project-dock').selectOption('float');
   await page.locator('#mr-ws-theme').selectOption('graphite');
   await page.locator('#mr-ws-name').fill('Layout de teste');
   await page.locator('#mr-ws-save').click();
   assert.equal(await page.locator('#mr-ws-status').textContent(),'Layout salvo.');
   await close(page);
   assert((await geometry('#inspector')).x < (await geometry('#palco')).x &&
          (await geometry('#palco')).x < (await geometry('#hierarchy')).x);
   assert.equal(await page.locator('html').getAttribute('data-mr-workspace-theme'),'graphite');
   const win='.mr-ws-float[data-mr-float="project-dock"]';
   const bar=page.locator(win+' .mr-ws-drag');
   const start=await geometry(win);
   await bar.press('Shift+ArrowRight');
   assert.equal((await geometry(win)).x,start.x+32);
   const at=await bar.boundingBox();
   await page.mouse.move(at.x+55,at.y+12);
   await page.mouse.down();await page.mouse.move(at.x+95,at.y-28);await page.mouse.up();
   const after=await geometry(win);
   assert(after.x >= start.x+71 && after.y < start.y);
   assert(await page.evaluate(()=>window.__original[0]===document.querySelector('#canvas')&&
      window.__original[1]===document.querySelector('#x')));
   await page.reload();
   assert.equal((await geometry(win)).x,after.x);
   assert.equal((await geometry(win)).y,after.y);
   // Responsive suspension for constrained heights then resume without losing preference.
   await page.setViewportSize({width:844,height:390});
   await page.locator(win).waitFor({state:'detached'});
   assert.equal(await page.locator('#project-dock').evaluate(el=>el.parentElement.className),'columns');
   await page.setViewportSize({width:1350,height:850});
   await page.locator(win).waitFor();
   assert.equal((await geometry(win)).x,after.x);
   await open(page);
   const popupPromise=page.waitForEvent('popup');
   await page.locator('#mr-ws-mirror').click();
   const popup=await popupPromise;
   await popup.waitForFunction(()=>document.title==='Mossrail · Palco espelhado'&&
        document.querySelector('canvas')?.width>300);
   assert.equal(await popup.locator('p').innerText(),'Palco espelhado · somente leitura');
   const mirrorDigest=await popup.locator('canvas').evaluate(el=>el.toDataURL());
   assert.equal(mirrorDigest,await page.locator('#canvas').evaluate(el=>el.toDataURL()));
   await popup.close();
   await page.locator('#mr-ws-place-palco').selectOption('float');
   await close(page);
   await page.locator('#mr-ws-stage-empty').waitFor();
   await page.locator('.mr-ws-float[data-mr-float=palco] #canvas').waitFor();
   await page.locator('.mr-ws-float[data-mr-float=palco]').getByRole('button',{name:'Fixar Palco'}).click();
   await page.locator('#mr-ws-stage-empty').waitFor({state:'hidden'});
   await page.locator('#mr-ws-overlay').getByRole('button',{name:'Fixar Projeto'}).click();
   assert.equal(await page.locator(win).count(),0);
   // Existing controls remain functional after moving a panel.
   await page.locator('#tab-console').click();
   await page.locator('#project-console').waitFor({state:'visible'});
   await open(page);
   await page.locator('#mr-ws-reset').click();
   await close(page);
   await orig();
   assert.equal(await page.locator('#mr-ws-overlay section').count(),0);
   await open(page);
   await page.locator('#mr-ws-library').selectOption('Layout de teste');
   await page.locator('#mr-ws-load').click();
   assert.equal(await page.locator('#mr-ws-theme').inputValue(),'graphite');
   await page.locator('#mr-ws-delete').click();
   assert.equal(await page.locator('#mr-ws-library option').count(),1);
   await close(page);
   assert.deepEqual(errors,[]);
   const phone=await browser.newContext({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
   const mobile=await phone.newPage();
   await mobile.goto(mainURL);
   await open(mobile);
   assert(await mobile.locator('#mr-ws-place-hierarchy option[value=float]').evaluate(el=>el.disabled), JSON.stringify(await mobile.evaluate(()=>({w:innerWidth,avail:visualViewport.width, client:document.documentElement.clientWidth, m:matchMedia('(min-width:641px) and (min-height:481px)').matches}))));
   await mobile.locator('#mr-ws-place-hierarchy').selectOption('right');
   await mobile.locator('#mr-ws-theme').selectOption('contrast');
   await close(mobile);
   assert.equal(await mobile.locator('html').getAttribute('data-mr-workspace-theme'),'contrast');
   const m=await geometry('#hierarchy',mobile), i=await geometry('#inspector',mobile);
   assert(m.y>i.y && m.x===i.x);
   assert(await mobile.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth));
   await phone.close();
   await context.close();
   console.log('Workspace Chromium: default, dock, float, keyboard/pointer drag, persistence, live canvas mirror and mobile PASS');
 }finally{
   if(browser)await browser.close();
   fs.rmSync(temp,{recursive:true,force:true});
 }
}
main().catch(e=>{console.error(e);process.exitCode=1});
