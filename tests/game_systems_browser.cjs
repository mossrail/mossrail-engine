const assert=require('node:assert/strict');
const {chromium}=require('playwright');
(async()=>{
 const b=await chromium.launch({executablePath:process.env.OFICINA_CHROMIUM||undefined,args:['--no-sandbox']});
 try {
  const tab=await b.newPage({isMobile:true,hasTouch:true,viewport:{width:390,height:760}});
  const errors=[];
  tab.on('pageerror',err=>errors.push(String(err)));
  const url=process.env.OFICINA_SYSTEMS_URL||'http://127.0.0.1:8796/demos/game-systems/';
  await tab.addInitScript(()=>{
   if(!sessionStorage.seeded){
    localStorage.setItem('oficina:seed-trail:a',JSON.stringify({version:1,revision:3,data:{position:0,seeds:[]}}));
    sessionStorage.seeded='1';
   }
  });
  await tab.goto(url);
  await tab.getByRole('status').filter({hasText:'versão antiga'}).waitFor();
  await tab.keyboard.press('ArrowRight');
  await tab.locator('[aria-current=location][aria-label*="casa 2"]').waitFor();
  await tab.locator('[data-action=collect]').tap();
  await tab.locator('#score').filter({hasText:'Sementes: 1 de 3'}).waitFor();
  await tab.locator('[data-action=right]').tap();
  await tab.locator('[aria-current=location][aria-label*="casa 3"]').waitFor();
  await tab.locator('[data-action=right]').focus();
  await tab.keyboard.press('Enter');
  await tab.locator('[aria-current=location][aria-label*="casa 4"]').waitFor();
  await tab.locator('#language').selectOption('en');
  await tab.getByRole('heading',{name:'Seed trail'}).waitFor();
  await tab.reload();
  await tab.locator('[aria-current=location][aria-label*="tile 4"]').waitFor();
  assert.equal(await tab.locator('#score').textContent(),'Seeds: 1 of 3');
  assert.equal(await tab.locator('html').getAttribute('lang'),'en');
  await tab.locator('#language').selectOption('ar');
  await tab.getByRole('heading',{name:'مسار البذور'}).waitFor();
  assert.equal(await tab.locator('html').getAttribute('dir'),'rtl');
  assert.equal(await tab.locator('#score').textContent(),'بذرة واحدة (١ من ٣)');
  assert.equal(await tab.locator('[data-action=right]').evaluate(e=>getComputedStyle(e).direction),'ltr');
  await tab.reload();
  await tab.getByRole('heading',{name:'مسار البذور'}).waitFor();
  assert.equal(await tab.locator('html').getAttribute('lang'),'ar');
  await tab.locator('#language').selectOption('en-XA');
  assert.match(await tab.locator('#heading').textContent(),/^［.*］$/);
  assert.equal(await tab.locator('html').getAttribute('dir'),'ltr');
  const metrics=await tab.evaluate(()=>{
   const e=document.createElement('p');
   e.style.cssText='width:24px;white-space:nowrap;overflow:hidden';
   e.textContent=document.querySelector('#heading').textContent;
   document.body.append(e);
   const clipped=OficinaGameSystems.textOverflow(e);
   e.style.width='100%';
   const fit=OficinaGameSystems.textOverflow(e);
   e.remove();
   return {clipped,fit,detached:OficinaGameSystems.textOverflow(e)};
  });
  assert.equal(metrics.clipped.clipped,true);
  assert.ok(metrics.clipped.horizontal>0);
  assert.equal(metrics.fit.clipped,false);
  assert.equal(metrics.detached,null);
  await tab.evaluate(()=>{
   const k='oficina:seed-trail:';
   const a=JSON.parse(localStorage.getItem(k+'a')), b=JSON.parse(localStorage.getItem(k+'b'));
   localStorage.setItem(k+(a.revision>b.revision?'a':'b'),'{broken');
  });
  await tab.reload();
  await tab.getByRole('status').filter({hasText:'تمت استعادة النسخة السابقة'}).waitFor();
  assert.deepEqual(errors,[]);
  if(process.env.OFICINA_SYSTEMS_SCREENSHOT) await tab.screenshot({path:process.env.OFICINA_SYSTEMS_SCREENSHOT});
  console.log('OK browser: migrated v1, pressed with keyboard and touch, navigated by focused button, verified RTL Arabic plural and pseudo clipping, persisted reload, recovered corrupt slot');
 } finally { await b.close(); }
})().catch(e=>{console.error(e);process.exitCode=1});
