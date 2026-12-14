'use strict';
const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..'), dir=path.join(root,'fixtures/studio-grade/interface');
const output=process.argv[2]; if(output)fs.mkdirSync(output,{recursive:true});
const panels=[['title','heading','Posto Leste'],['mission','region','Missão atual'],['notes','complementary','Notas do posto'],['continue','button','Continuar'],['route','button','Rever rota']];
(async()=>{
 const browser=await chromium.launch({...(process.env.MOSSRAIL_CHROMIUM?{executablePath:process.env.MOSSRAIL_CHROMIUM}:{}),headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
 const evidence=[];
 try{
 for(const [name,w,h,touch,reduce] of [['desk',1280,800,false,false],['portrait',390,844,true,true],['landscape',844,390,true,true]]){
   const context=await browser.newContext({viewport:{width:w,height:h},hasTouch:touch,reducedMotion:reduce?'reduce':'no-preference'});
   const page=await context.newPage();const errors=[];page.on('pageerror',e=>errors.push(String(e)));
   await page.route('**/*',async route=>{
    const url=new URL(route.request().url()), file=url.pathname.slice(1);
    if(url.hostname!=='mossrail.test')return route.abort();
    const allowed={'ronda-post.html':[dir,'text/html'],'ronda-post.css':[dir,'text/css'],
                   'studio-ronda-ui.mjs':[path.join(root,'tools'),'text/javascript'],'posto-preview.png':[dir,'image/png']};
    if(!allowed[file])return route.abort();
    await route.fulfill({body:fs.readFileSync(path.join(allowed[file][0],file)),contentType:allowed[file][1]});
   });
   await page.goto('https://mossrail.test/ronda-post.html');await page.waitForFunction(()=>window.rondaUI);
   if(touch)await page.locator('html').evaluate(el=>{el.style.setProperty('--safe-bottom','24px');el.style.setProperty('--safe-inline','30px')});
   const state=()=>page.locator('main').getAttribute('data-state');
   const observed=[];
   for(const [id,role,label] of panels){
      const verify=page.getByRole(role,{name:label,exact:true});assert(await verify.isVisible(),name+' missing '+id);
      const el=page.locator('#'+id);const b=await el.boundingBox();
      observed.push({id,role,name:label,rect:[b.x,b.y,b.width,b.height],focusable:role==='button'});
   }
   const layout=await page.evaluate(()=>({width:document.documentElement.clientWidth,
      scroll:document.documentElement.scrollWidth,
      safeBottom:parseFloat(getComputedStyle(document.querySelector('main')).paddingBottom),
      safeLeft:parseFloat(getComputedStyle(document.querySelector('main')).paddingLeft),
      motion:getComputedStyle(document.querySelector('#continue')).transitionDuration,
      cut:[...document.querySelectorAll('header, h1, h2, p, button:not([hidden]), dt, dd')].filter(e=>e.clientWidth&&e.scrollWidth>e.clientWidth+1).map(e=>e.textContent),
      smallestVisibleButton:Math.min(...[...document.querySelectorAll('button:not([hidden])')].map(e=>e.getBoundingClientRect().height))
    }));
   assert.equal(layout.width,layout.scroll);assert.deepEqual(layout.cut,[]);assert(layout.smallestVisibleButton>=44);
   if(touch){assert(layout.safeLeft>=30&&layout.safeBottom>=24);assert.equal(layout.motion,'0s');}
   if(output)await page.screenshot({path:path.join(output,name+'-ready.png'),fullPage:true});
   await page.keyboard.press('Tab');assert(await page.locator('#continue').evaluate(e=>e.matches(':focus-visible')));
   await page.keyboard.press('ArrowRight');assert.equal(await page.evaluate(()=>document.activeElement.id),'route');
   await page.keyboard.press('Enter');assert.equal(await state(),'route');assert(await page.locator('[data-role=route]').isVisible());
   await page.keyboard.press('Escape');assert.equal(await state(),'ready');
   if(touch)await page.getByRole('button',{name:'Continuar'}).tap();
   else {await page.getByRole('button',{name:'Continuar'}).hover();assert.notEqual(await page.locator('#continue').evaluate(e=>getComputedStyle(e).boxShadow),'none');
     await page.mouse.down();assert(await page.locator('#continue').evaluate(e=>e.matches(':active')));await page.mouse.up();}
   assert.equal(await state(),'loading');assert(await page.getByRole('button',{name:'Em andamento'}).isDisabled());
   await page.getByRole('alert').waitFor();assert.equal(await state(),'error');
   if(output&&name==='portrait')await page.screenshot({path:path.join(output,'portrait-error.png'),fullPage:true});
   await page.evaluate(()=>{for(let i=0; i<3&&window.rondaUI.inspect().selected!=="retry";i++){window.rondaUI.inputGamepad({});window.rondaUI.inputGamepad({right:true});}window.rondaUI.inputGamepad({});window.rondaUI.inputGamepad({accept:true});});
   assert.equal(await state(),'loading');
   await page.waitForFunction(()=>document.querySelector('main').dataset.state==='success');
   await page.evaluate(()=>{window.rondaUI.inputGamepad({});window.rondaUI.inputGamepad({cancel:true});});
   assert.equal(await state(),'ready');assert.deepEqual(errors,[]);
   evidence.push({name,viewport:[w,h],observed,layout,gamepad:'injected snapshot',touch:touch?'simulated':'not used',
       controls:['focus','arrows','enter','escape','disabled','loading','error','retry','success','gamepad-cancel',touch?'tap':'hover-and-press']});
   await context.close();
 }
 }finally{await browser.close();}
 console.log(JSON.stringify({schema:'mossrail.studio-ui-browser/v1',evidence}));
})().catch(e=>{console.error(e);process.exitCode=1});
