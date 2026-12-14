'use strict';
const assert=require('node:assert/strict');
const crypto=require('node:crypto');
const cp=require('node:child_process');
const fs=require('node:fs');
const path=require('node:path');
const os=require('node:os');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');

const root=path.resolve(__dirname,'..');
const base=path.resolve(process.argv[2]||path.join(root,'../runtime06-web'));
const game=require('../demos/portable/ronda-neon/project.json');
const script=require('../demos/portable/ronda-neon/input.json');
const temp=fs.mkdtempSync(path.join(os.tmpdir(),'mossrail-accessibility-browser-'));
const digest=p=>crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const files=dir=>Object.fromEntries(fs.readdirSync(dir,{withFileTypes:true})
 .filter(f=>f.isFile()).map(f=>[f.name,digest(path.join(dir,f.name))]));
const awaitBoot=page=>page.waitForFunction(()=>globalThis.OficinaPortable&&globalThis.MossrailA11yAdapter,{},{timeout:25000});

(async()=>{
 const initial=files(base);
 const file=path.join(temp,'ronda.html');
 const captions=path.join(temp,'transcripts.json');
 const keeper=game.actors.find(a=>a.id==='keeper');
 fs.writeFileSync(captions,JSON.stringify({keeper:keeper.dialogue.replace(/\s+/g,' ')}));
 const pack=cp.spawnSync('python3',['tools/portable_runtime/package_accessibility.py',base,'--out',file,
                                   '--transcripts',captions],{encoding:'utf8',cwd:root,timeout:30000});
 assert.equal(pack.status,0,pack.stdout+pack.stderr);

 const keyMap={left:1,right:2,up:4,down:8,jump:16,interact:32};
 const changes=new Map(script.events.map(e=>[e.frame,e.keys.reduce((m,k)=>m|keyMap[k],0)]));
 let mask=0;
 const inputs=Array.from({length:200},(_,i)=>{if(changes.has(i))mask=changes.get(i);return mask;});
 const native=cp.spawnSync(path.join(base,'oficina-replay'),[],{
   input:inputs.join('\n')+'\n',encoding:'utf8',maxBuffer:16*1024*1024,timeout:30000
 });
 assert.equal(native.status,0,native.stdout+native.stderr);
 const oracle=native.stdout.trim().split('\n').map(line=>JSON.parse(line));
 assert.equal(oracle.length,200);
 assert.equal(oracle[178].state.goal,true);

 const browser=await chromium.launch({
   executablePath:process.env.CHROMIUM||'/tmp/mossrail-select-chromium',args:['--no-sandbox'],timeout:25000
 });
 try{
  const context=await browser.newContext({offline:true,isMobile:true,hasTouch:true,
                                         viewport:{width:390,height:760}});
  await context.addInitScript(()=>{
    // Browser testing only: deterministic Gamepad API input, not physical hardware.
    Object.defineProperty(navigator,'getGamepads',{value:()=>globalThis.fixturePads||[]});
  });
  const page=await context.newPage();
  page.setDefaultTimeout(12000);
  const errors=[], outbound=[];
  page.on('pageerror',e=>errors.push(String(e)));
  page.on('request',r=>{if(/^https?:/i.test(r.url()))outbound.push(r.url());});
  const url=pathToFileURL(file).href;
  await page.goto(url,{timeout:25000});
  await awaitBoot(page);

  const panel=page.locator('#mossrail-a11y-settings');
  await panel.locator('summary').click();
  const text=page.locator('#mossrail-a11y-text_pct'), contrast=page.locator('#mossrail-a11y-contrast');
  const checkbox=key=>key==='captions' ? panel.getByRole('checkbox',{name:'Mostrar legendas'}) : panel.locator('#mossrail-a11y-'+key);
  assert.equal(await panel.evaluate(n=>n.open),true);
  for(const control of [text,contrast,checkbox('captions'),checkbox('reduced_motion')]){
   assert.ok(await control.evaluate(n=>[...n.labels].some(l=>l.textContent.trim().length>0)));
  }
  const cdp=await context.newCDPSession(page);
  const shape=await cdp.send('Accessibility.getFullAXTree');
  const named=shape.nodes.filter(n=>!n.ignored&&n.name?.value);
  assert.ok(named.some(n=>n.role?.value==='combobox'&&/texto/i.test(n.name.value)));
  assert.ok(named.some(n=>n.role?.value==='checkbox'&&/legenda/i.test(n.name.value)));
  const getSize=()=>text.evaluate(n=>parseFloat(getComputedStyle(n).fontSize));
  const initialSize=await getSize();
  await text.selectOption('150');
  await contrast.selectOption('high');
  await checkbox('reduced_motion').check();
  await checkbox('limit_flashes').check();
  await checkbox('captions').check();
  assert.ok(await getSize()>initialSize);
  assert.equal(await text.evaluate(n=>getComputedStyle(n).color),'rgb(255, 255, 255)');
  assert.equal(await text.evaluate(n=>getComputedStyle(n).backgroundColor),'rgb(0, 0, 0)');
  const visualFlags=await page.evaluate(()=>[document.documentElement.dataset.mossrailReducedMotion,
                                               document.documentElement.dataset.mossrailLimitFlashes]);
  assert.deepEqual(visualFlags,['true','true']);
  const stored=await page.evaluate(()=>MossrailA11yAdapter.prefs.get());
  assert.equal(stored.text_pct,150);
  assert.equal(stored.contrast,'high');
  assert.equal(stored.captions,true);
  assert.equal(stored.reduced_motion,true);
  assert.equal(stored.limit_flashes,true);
  await page.reload({timeout:25000});
  await awaitBoot(page);
  assert.deepEqual(await page.evaluate(()=>MossrailA11yAdapter.prefs.get()),stored);

  const live=page.locator('#mossrail-a11y-captions[role="status"]');
  assert.equal(await page.locator('#mossrail-a11y-captions').count(),1);
  assert.match(await live.getAttribute('aria-live'),/polite|assertive/);
  const captioned=await page.evaluate(masks=>{
    const replay=OficinaPortable.replay(masks);
    return {observed:replay.at(-1).state,caption:document.querySelector('#mossrail-a11y-captions').textContent};
  },inputs.slice(0,21));
  assert.equal(captioned.observed.dialogue.actor,'keeper');
  assert.match(captioned.caption,/EAST GATE IS OPEN/i);
  const replay=await page.evaluate(masks=>OficinaPortable.replay(masks),inputs);
  assert.deepEqual(replay,oracle); // Native C++ vs portable WASM state/RGBA/PCM with prefs enabled.

  async function reset(prefs){
   await page.evaluate(prefs=>{
    globalThis.fixturePads=[];
    MossrailA11yAdapter.prefs.reset();
    MossrailA11yAdapter.prefs.set(prefs);
    document.activeElement?.blur();
    document.querySelector('#reset').click();
   },prefs||{});
  }
  const waitX=x=>page.waitForFunction(x=>
   OficinaPortable.state().entities.find(n=>n.id==='player').pivot[0]>=x,x);
  await reset();
  if(!await panel.evaluate(n=>n.open)) await panel.locator('summary').click();
  await panel.locator('#mossrail-a11y-action').selectOption('2');
  await panel.getByRole('button',{name:'Definir tecla',exact:true}).click();
  await page.keyboard.press('l');
  assert.equal(await page.evaluate(()=>MossrailA11yAdapter.prefs.get().remap.KeyL),2);
  await checkbox('toggle_hold').check();
  await panel.locator('summary').click();
  await page.evaluate(()=>document.activeElement?.blur());
  await page.keyboard.press('l');
  await waitX(88); // move after keyup only if the control was latched
  await page.keyboard.press('l');
  await page.waitForFunction(()=>OficinaPortable.state().entities.find(n=>n.id==='player').velocity[0]===0);

  await reset();
  await page.evaluate(()=>{
   globalThis.fixturePads=[{connected:true,mapping:'standard',axes:[.85,0],buttons:[]}];
  });
  await waitX(88);
  await page.evaluate(()=>{globalThis.fixturePads=[];});
  await page.waitForFunction(()=>OficinaPortable.state().entities.find(n=>n.id==='player').velocity[0]===0);

  await reset();
  const right=page.getByRole('button',{name:'Direita',exact:true});
  await right.scrollIntoViewIfNeeded();
  const box=await right.boundingBox();
  assert.ok(box);
  const point={x:Math.floor(box.x+box.width/2),y:Math.floor(box.y+box.height/2)};
  await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[point]});
  await waitX(88);
  await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
  await page.waitForFunction(()=>OficinaPortable.state().entities.find(n=>n.id==='player').velocity[0]===0);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth===innerWidth),true);
  assert.deepEqual(errors,[]);
  assert.deepEqual(outbound,[]);
  assert.deepEqual(files(base),initial);
  console.log('OK Chromium offline: labelled preferences and AX tree, persistence, captions from replay, live remap/latch, emulated controller/touch, and 200 exact native/WASM frames.');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>fs.rmSync(temp,{recursive:true,force:true}));
