'use strict';
const assert=require('node:assert/strict');
const cp=require('node:child_process');
const crypto=require('node:crypto');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'..');
const base=path.resolve(process.argv[2]||path.join(root,'../runtime06-web'));
const temp=fs.mkdtempSync(path.join(os.tmpdir(),'mossrail-narrative-browser-'));
const profile=path.join(root,'fixtures/narrative-portable/ronda.json');
const actions=path.join(root,'fixtures/narrative-portable/actions.json');
const inputs=require('../demos/portable/ronda-neon/input.json').events;
const sha=p=>crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const el=(p,id)=>p.locator('#mossrail-narrative-'+id);
const inspect=p=>p.evaluate(()=>OficinaPortable.extensions().narrative.state);
const keyCodes={right:'ArrowRight',up:'ArrowUp',down:'ArrowDown',left:'ArrowLeft',interact:'e',jump:'Space'};

function run(program,args){
 const proc=cp.spawnSync(program,args,{cwd:root,encoding:'utf8',timeout:30000});
 assert.equal(proc.status,0,proc.stdout+proc.stderr+String(proc.error||''));
 return proc.stdout;
}

async function open(browser,file){
 const context=await browser.newContext({offline:true,viewport:{width:850,height:780}});
 await context.addInitScript(()=>{
  let time=100, pending=[];
  window.requestAnimationFrame=cb=>{pending.push(cb);return pending.length;};
  window.fixtureAdvance=count=>{
   for(let i=0;i<count;i++){
    time+=1000/60+0.001;
    const due=pending;pending=[];
    for(const callback of due)callback(time);
   }
  };
 });
 const page=await context.newPage(),net=[],errors=[];
 page.setDefaultTimeout(12000);
 page.on('pageerror',e=>errors.push(String(e)));
 page.on('request',r=>{if(/^https?:/i.test(r.url()))net.push(r.url());});
 await page.goto(pathToFileURL(file).href,{timeout:25000});
 await page.waitForFunction(()=>OficinaPortable?.extensions()?.narrative,undefined,{polling:50,timeout:25000});
 let active=[], nextTick=0;
 await page.evaluate(()=>window.fixtureAdvance(1)); // initialize live loop timestamp, not a native tick
 async function drive(until){
  await page.evaluate(()=>document.activeElement?.blur());
  for(const event of inputs){
   if(event.frame<nextTick||event.frame>=until)continue;
   if(event.frame>nextTick){
    await page.evaluate(count=>window.fixtureAdvance(count),event.frame-nextTick);
    nextTick=event.frame;
   }
   for(const key of active.filter(key=>!event.keys.includes(key)))await page.keyboard.up(keyCodes[key]);
   for(const key of event.keys.filter(key=>!active.includes(key)))await page.keyboard.down(keyCodes[key]);
   active=event.keys;
  }
  await page.evaluate(count=>window.fixtureAdvance(count),until-nextTick);
  nextTick=until;
  assert.equal(await page.evaluate(()=>OficinaPortable.frame()),until);
 }
 async function end(){
  assert.deepEqual(net,[]);
  assert.deepEqual(errors,[]);
  await context.close();
 }
 return {page,drive,end};
}
const journal=(page,quest)=>el(page,'journal').locator('[data-journal-quest="'+quest+'"]');
const choice=(page,id)=>el(page,'choices').locator('[data-choice="'+id+'"]');

(async()=>{
 const file=path.join(temp,'ronda.html'), voice=path.join(temp,'keeper-voice.wav');
 const identity=path.join(base,'IDENTIDADE.json');
 const sources=[profile,actions,identity,path.join(base,'index.html')];
 const pins=sources.map(sha);
 run('ffmpeg',['-hide_banner','-loglevel','error','-f','lavfi','-i',
               'flite=text=Follow the lights:voice=slt','-ac','1','-c:a','pcm_s16le',voice]);
 const report=JSON.parse(run('python3',['tools/portable_runtime/package_narrative.py',base,
   '--profile',profile,'--media-root',temp,'--out',file]));
 assert.equal(report.wasm_sha256,JSON.parse(fs.readFileSync(identity)).wasm_sha256);
 assert.equal(report.index_sha256,sha(file));

 const browser=await chromium.launch({executablePath:process.env.CHROMIUM||'/tmp/mossrail-select-chromium',
                                      args:['--no-sandbox'],timeout:25000});
 try{
  const good=await open(browser,file), p=good.page;
  assert.ok(await el(p,'panel').isVisible());
  assert.equal(await journal(p,'patrol').getAttribute('data-status'),'active');
  assert.equal(await journal(p,'watch').getAttribute('data-status'),'locked');
  assert.equal(await journal(p,'archive').getAttribute('data-status'),'locked');
  assert.equal(await p.locator('[data-quest="archive"]').isVisible(),false);
  assert.equal((await inspect(p)).state.dialogue,null);
  await good.drive(20);
  assert.equal((await inspect(p)).frame,19);
  assert.equal((await inspect(p)).fault,null);
  assert.equal((await inspect(p)).state.quests.patrol.stage,'exit');
  assert.match(await el(p,'dialogue-text').textContent(),/O portão leste está aberto/);
  assert.match(await el(p,'subtitle').textContent(),/Siga as luzes/);
  assert.equal(await el(p,'media').locator('audio').count(),0);

  await el(p,'locale').selectOption('en');
  assert.match(await el(p,'speaker').textContent(),/Keeper/);
  assert.match(await el(p,'dialogue-text').textContent(),/The east gate is open/);
  assert.match(await el(p,'subtitle').textContent(),/Follow the lights/);
  const voiceNode=el(p,'media').locator('audio');
  await voiceNode.evaluate(el=>{el.preload='auto';el.load();});
  await p.waitForFunction(()=>document.querySelector('#mossrail-narrative-media audio')?.readyState>=2,
                          undefined,{polling:50});
  const sound=await voiceNode.evaluate(el=>({source:el.src.slice(0,22),autoplay:el.autoplay,
     paused:el.paused,time:el.currentTime,controls:el.controls,duration:el.duration}));
  assert.deepEqual({...sound,duration:null},{source:'data:audio/wav;base64,',autoplay:false,paused:true,
                     time:0,controls:true,duration:null});
  assert.ok(sound.duration>0.6&&sound.duration<5);
  assert.equal((await inspect(p)).frame,19);

  await choice(p,'follow-lights').click();
  assert.match(await el(p,'dialogue-text').textContent(),/Good patrol/);
  assert.equal((await inspect(p)).state.variables.follow,true);
  assert.equal((await inspect(p)).state.variables.trust,2);
  assert.equal(await journal(p,'watch').getAttribute('data-status'),'available');
  await p.locator('[data-quest="watch"]').click();
  assert.equal(await journal(p,'watch').getAttribute('data-status'),'active');
  await el(p,'close').click();
  await good.drive(179);
  assert.equal(await p.evaluate(()=>OficinaPortable.state().goal),true);
  assert.equal((await inspect(p)).frame,178);
  assert.equal(await journal(p,'patrol').getAttribute('data-status'),'complete');
  assert.equal(await journal(p,'watch').getAttribute('data-status'),'complete');
  assert.equal(await journal(p,'archive').getAttribute('data-status'),'available');
  await p.locator('[data-quest="archive"]').click();
  const reached=await inspect(p);
  assert.deepEqual(reached.state.variables,{follow:true,reputation:3,trust:3,marks:12});
  assert.equal(reached.state.quests.archive.status,'complete');
  assert.deepEqual(reached.view.codex,['codex.exit','codex.watch','codex.archive']);
  assert.match(await el(p,'codex').textContent(),/The east exit/);
  assert.match(await el(p,'codex').textContent(),/A guarda arquivou/);
  assert.equal(await el(p,'media').locator('audio').count(),0);
  await good.end();

  const other=await open(browser,file), q=other.page;
  await other.drive(20);
  await choice(q,'decline').click();
  await el(q,'close').click();
  await other.drive(179);
  assert.equal(await q.evaluate(()=>OficinaPortable.state().goal),true);
  const declined=await inspect(q);
  assert.deepEqual(declined.state.variables,{follow:false,reputation:0,trust:-1,marks:0});
  assert.equal(await journal(q,'patrol').getAttribute('data-status'),'active');
  assert.equal(declined.state.quests.patrol.stage,'return');
  assert.ok(await journal(q,'patrol').locator('[data-objective=report]').count());
  assert.equal(await journal(q,'watch').getAttribute('data-status'),'locked');
  assert.equal(await journal(q,'archive').getAttribute('data-status'),'locked');
  assert.deepEqual(declined.view.codex,[]);
  await other.end();
  assert.deepEqual(sources.map(sha),pins);
  console.log('OK Chromium offline: native Keeper interaction at 19 and goal at 178, both dialogue branches, prerequisites and all three quest kinds, distinct outcomes/codex/variables, localized subtitles and decoded local voice without autoplay or network, verified WASM unchanged.');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>fs.rmSync(temp,{recursive:true,force:true}));
