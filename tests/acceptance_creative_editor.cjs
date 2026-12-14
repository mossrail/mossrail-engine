'use strict';
const assert=require('node:assert/strict');
const path=require('node:path'),fs=require('node:fs'),crypto=require('node:crypto');
const {chromium}=require('playwright');
const ROOT=path.resolve(__dirname,'..'), documentPath=path.join(ROOT,'fixtures/studio-grade/creative-core/ronda-document.json');
const ref=path.join(ROOT,'fixtures/studio-grade/unified-editor/user-reference.png');
const sha=x=>crypto.createHash('sha256').update(x).digest('hex');
const allowed=new Map([
  ...['workbench.html','workbench.js','workbench.css','reference-layout.css','reference-controls.js','raster-animation.js','core.js','floating.html','floating.js'].map(x=>['/tools/creative-studio/'+x,x.endsWith('.html')?'text/html':x.endsWith('.css')?'text/css':'application/javascript']),
  ...['reference-forest.png','mossrail-reference-mark.png'].map(x=>['/tools/creative-studio/'+x,'image/png']),
  ['/fixtures/studio-grade/creative-core/ronda-document.json','application/json'],
  ['/demos/portable/ronda-neon-gerador/art/game/rua.png','image/png']]);
(async()=>{
  const browser=await chromium.launch({ ...(process.env.MOSSRAIL_CHROMIUM?{executablePath:process.env.MOSSRAIL_CHROMIUM}:{}),
    headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
  try{
    const context=await browser.newContext({viewport:{width:1672,height:941}});
    await context.route('**/*',route=>{
      const u=new URL(route.request().url());
      if(u.hostname!=='mossrail.test'||!allowed.has(u.pathname))return route.abort();
      return route.fulfill({path:ROOT+u.pathname,contentType:allowed.get(u.pathname)});
    });
    const page=await context.newPage(), errors=[];page.on('pageerror',e=>errors.push(String(e)));
    await page.goto('http://mossrail.test/tools/creative-studio/workbench.html#empty');
    assert(await page.locator('#undo').isDisabled());
    await page.getByRole('button',{name:'Projeto de exemplo'}).click();
    await page.getByRole('status').filter({hasText:'Ronda Neon · hybrid'}).waitFor();
    const before=await page.evaluate(()=>mossWorkbenchFrame);
    const ids=['hier-title','view-title','inspector-title','timeline-title','assets-title'];
    const coords=await page.evaluate(ids=>ids.map(x=>{const p=document.getElementById(x).getBoundingClientRect();return [p.left,p.top];}),ids);
    assert(coords[0][0]<coords[1][0]&&coords[1][0]<coords[2][0]&&coords[3][1]>coords[0][1]&&coords[4][1]===coords[3][1]&&coords[4][0]<coords[3][0]);
    const screenshot=await page.screenshot();
    await page.locator('#dock').click();assert.equal(await page.locator('#workspace').getAttribute('data-dock'),'left');
    await page.locator('#dock').click();
    const beforeHover=await page.locator('#grid').evaluate(x=>getComputedStyle(x).backgroundColor);
    // Use an unselected button for visual hover; a pressed button has its own color.
    const unselected=page.locator('#dock');const style=()=>unselected.evaluate(x=>getComputedStyle(x).backgroundColor);
    const origin=await style();await unselected.hover();assert.notEqual(await style(),origin);
    await page.locator('#depth').focus();await page.keyboard.press('Tab');
    assert.equal(await page.evaluate(()=>document.activeElement.id),'grid');
    assert.equal(await page.locator('#grid').evaluate(x=>getComputedStyle(x).outlineColor),'rgb(133, 255, 233)');
    const selColor=await page.locator('[data-work=hybrid]').evaluate(x=>getComputedStyle(x).borderTopColor);
    assert.equal(selColor,'rgb(45, 224, 192)');
    await page.locator('[data-work="2d"]').click();
    await page.locator('#x').fill('1');await page.locator('#y').fill('1');
    await page.locator('#apply').click();
    let current=await page.evaluate(()=>mossWorkbenchFrame);
    assert.equal(current.w,14);assert.deepEqual(current.rgba.slice(4*15,4*15+4),[67,227,205,255]);
    await page.locator('[data-work="3d"]').click();
    assert(await page.locator('#depth').isEnabled());
    await page.locator('.shortcuts summary').click();await page.locator('#shortcut').fill('v');await page.locator('#shortcut').press('Tab');
    await page.locator('#preview').focus();await page.keyboard.press('v');
    assert.equal(await page.locator('#depth').getAttribute('aria-pressed'),'true');
    const pos=await page.locator('#preview').boundingBox();
    await page.mouse.move(pos.x+pos.width/2,pos.y+pos.height/2);
    await page.mouse.down();await page.mouse.move(pos.x+pos.width/2,pos.y+pos.height/2-20,{steps:3});await page.mouse.up();
    assert(+await page.locator('#z').inputValue()>4);
    await page.locator('[data-work="hybrid"]').click();
    const popupPromise=context.waitForEvent('page');await page.locator('#detach').click();
    const popup=await popupPromise;await popup.getByRole('status').filter({hasText:'sincronizado'}).waitFor();
    await page.locator('#tree button',{hasText:'badge-place'}).click();await page.locator('#x').fill('36');await page.locator('#apply').click();
    await popup.waitForFunction(()=>globalThis.mossFloatingFrame&&JSON.parse(mossFloatingFrame.state).documents.scene.nodes['badge-place'].x===36);
    const untranslated=await page.evaluate(()=>mossWorkbenchFrame.rgba);
    await page.getByRole('spinbutton',{name:'Rotação Z'}).fill('15');
    await page.getByRole('spinbutton',{name:'Escala X'}).fill('120');
    await page.locator('#apply').click();
    await popup.waitForFunction(()=>globalThis.mossFloatingFrame&&JSON.parse(mossFloatingFrame.state).documents.scene.nodes['badge-place'].rz===15);
    const main=await page.evaluate(()=>mossWorkbenchFrame),floated=await popup.evaluate(()=>mossFloatingFrame);
    assert.notDeepEqual(main.rgba,untranslated);
    assert.equal(JSON.parse(main.state).documents.scene.nodes['badge-place'].sx,120);
    assert.deepEqual(floated,main);await popup.close();
    await page.locator('#timeline-title').scrollIntoViewIfNeeded();
    await page.getByRole('button',{name:'00 Base',exact:true}).click();
    assert.equal((await page.evaluate(()=>mossWorkbenchFrame)).state,before.state);
    await page.locator('#redo').click();
    const edited=(await page.evaluate(()=>mossWorkbenchFrame)).state;
    await page.locator('#files').setInputFiles({name:'segundo.json',mimeType:'application/json',buffer:fs.readFileSync(documentPath)});
    await page.getByRole('tab',{name:'segundo'}).waitFor();
    assert.notEqual((await page.evaluate(()=>mossWorkbenchFrame)).state,edited);
    await page.getByRole('tab',{name:'Ronda Neon'}).click();
    assert.equal((await page.evaluate(()=>mossWorkbenchFrame)).state,edited);
    await page.setViewportSize({width:480,height:760});
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    const mobile=await page.screenshot();
    assert(!errors.length,errors.join('\n'));
    if(process.argv[2]){
      const dir=path.resolve(process.argv[2]);fs.mkdirSync(dir,{recursive:true});
      fs.writeFileSync(path.join(dir,'desktop.png'),screenshot);fs.writeFileSync(path.join(dir,'portrait.png'),mobile);
    }
    console.log(JSON.stringify({verified:true,desktop:[1672,941],portrait:[480,760],panel_order:coords,
      reference_sha256:sha(fs.readFileSync(ref)),desktop_sha256:sha(screenshot),portrait_sha256:sha(mobile),
      independent_documents:2,detached_window_synced:true,physical_monitors_tested:false,
      tested_workspaces:['2d','3d','hybrid'],selected_border:selColor,focus_enabled:true,
      disabled_and_hover_verified:true,scene_gizmo_moved:true,rotation_and_scale_rendered:true,timeline_restored:true,captured_errors:errors.length}));
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
