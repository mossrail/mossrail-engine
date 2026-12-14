'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs/promises'),path=require('node:path'),os=require('node:os');
const {pathToFileURL}=require('node:url');
const {spawnSync}=require('node:child_process');
const {chromium}=require('playwright');
const math=require('../tools/replay-inspector.js');
const home=path.resolve(__dirname,'..'),ex=path.resolve(process.argv[2]||path.join(home,'tools/replay-inspector.html'));
const engine=path.resolve(process.argv[3]||path.join(home,'build/engine'));
const portable=process.argv[4]&&path.resolve(process.argv[4]);
const source=path.join(home,'demos/portable/ronda-neon');
const id=(p,name)=>p.locator('#ri-'+name);
const read=async f=>JSON.parse(await fs.readFile(f,'utf8'));
const tick=async p=>Number((await id(p,'tick').textContent()).match(/Tick (\d+)/)?.[1]);
const MASKS={left:1,right:2,up:4,down:8,jump:16,interact:32};
function run(cmd,args,options={}){
 const out=spawnSync(cmd,args,{encoding:'utf8',timeout:60000,...options});
 assert.equal(out.status,0,out.stderr||out.error);return out.stdout;
}
async function file(p,slot,filename){
 await id(p,'file-'+slot).setInputFiles(filename);
 await p.waitForFunction(name=>document.getElementById('ri-status').textContent==='Abri '+name+'.',path.basename(filename));
}
async function seek(p,t){
 await id(p,'seek').fill(String(t));await id(p,'seek').blur();
 assert.equal(await tick(p),t);
}
(async()=>{
 const temp=await fs.mkdtemp(path.join(os.tmpdir(),'mossrail-replay-ui-'));
 let browser;
 try{
  const original=path.join(source,'input.json'),input=await read(original);
  const alternate=path.join(temp,'input-different.json');
  await fs.writeFile(alternate,JSON.stringify({events:[...input.events.filter(x=>x.frame<120),{frame:120,keys:[]}]}));
  const a=path.join(temp,'native-a'),b=path.join(temp,'native-b');
  for(const [out,keys] of [[a,original],[b,alternate]])run(engine,['--project',source,'--frames','200','--input',keys,'--out',out,'--headless','1']);
  const left=path.join(a,'telemetry.json'),right=path.join(b,'telemetry.json');
  const saved=path.join(temp,'saves'),restored=path.join(temp,'native-resumed');
  await fs.mkdir(saved);
  const saves=['--save-root',saved,'--save-slot','test-replay-ui'];
  run(engine,['--project',source,'--frames','8','--out',path.join(temp,'native-save'),'--headless','1',...saves]);
  run(engine,['--project',source,'--frames','4','--out',restored,'--headless','1',...saves,'--resume','1']);

  const doc=await read(left);
  const compare=math.parseTrace(doc);
  const same=math.parseTrace(await read(left));
  assert.equal(math.frameDiff(compare,same,19),null);
  const reordered=JSON.parse(JSON.stringify(doc));reordered.frames[19].entities.reverse();
  assert.equal(math.frameDiff(compare,math.parseTrace(reordered),19),null);
  assert.throws(()=>math.parseTrace({...doc,start_frame:1}),/Estado ou tick/);
  assert.throws(()=>math.controls({events:[{frame:1,keys:['eval']}]},5),/Evento/);
  const sealed=path.join(temp,'sealed');
  await fs.cp(source,sealed,{recursive:true});
  run(path.join(home,'mossrail'),['--workspace',sealed,'project','migrate','--id','ronda-replay-ui']);
  const capsule=path.join(temp,'capsule.json');
  run('python3',[path.join(home,'tools/replay_capsule.py'),'export','--engine',engine,'--project',sealed,
                  '--input',path.join(sealed,'input.json'),'--frames','200','--out',capsule]);
  const tampered=path.join(temp,'capsule-bad.json'),short=await read(capsule);
  short.input.sha256='d'.repeat(64);
  await fs.writeFile(tampered,JSON.stringify(short));

  browser=await chromium.launch({executablePath:process.env.CHROMIUM||undefined,args:['--no-sandbox','--disable-dev-shm-usage','--disable-gpu','--no-zygote']});
  const p=await browser.newPage({viewport:{width:1366,height:850},offline:true});
  const errors=[],network=[];p.on('pageerror',e=>errors.push(String(e)));p.on('request',r=>{if(/^https?:/.test(r.url()))network.push(r.url());});
  await p.goto(pathToFileURL(ex).href);
  await file(p,'a',left);
  assert.match(await id(p,'a-meta').textContent(),/seed 73/);
  assert.match(await id(p,'a-input').textContent(),/Não registrada/);
  await id(p,'input-a').setInputFiles(original);
  await p.waitForFunction(()=>document.querySelector('#ri-status').textContent.includes('Entrada A carregada'));
  await seek(p,19);
  assert.equal(await id(p,'a-input').textContent(),'interact');
  assert.equal(JSON.parse(await id(p,'a-events').textContent())[0].actor,'keeper');
  assert.equal(JSON.parse(await id(p,'a-frame').textContent()).state.frame,19);
  await id(p,'next').click();assert.equal(await tick(p),20);
  await id(p,'prev').click();assert.equal(await tick(p),19);
  await id(p,'range').fill('50');assert.equal(await tick(p),50);
  await seek(p,0);
  await id(p,'rate').selectOption('.25');
  await id(p,'play').click();
  await p.waitForFunction(()=>Number(document.querySelector('#ri-seek').value)>0);
  await id(p,'play').click();
  const slow=await tick(p);
  assert(slow>0&&slow<20);
  await seek(p,0);
  await id(p,'rate').selectOption('4');
  await id(p,'play').click();
  await p.waitForFunction(()=>Number(document.querySelector('#ri-seek').value)>=20);
  await id(p,'play').click();
  await file(p,'b',right);
  await p.waitForFunction(()=>document.querySelector('#ri-compare-state').textContent.includes('tick 120'));
  await id(p,'input-b').setInputFiles(alternate);
  await p.waitForFunction(()=>document.querySelector('#ri-status').textContent.includes('Entrada B carregada'));
  await id(p,'first').click();
  assert.equal(await tick(p),120);
  assert.match(await id(p,'diff-path').textContent(),/\/state\/entities\/player/);
  assert.equal(await id(p,'a').getAttribute('data-different'),'true');
  await id(p,'prev').click();
  assert.equal(await id(p,'a').getAttribute('data-different'),'false');

  await file(p,'a',capsule);
  assert.match(await id(p,'a-meta').textContent(),/Cápsula verificada/);
  assert(await id(p,'input-a').isDisabled());
  await seek(p,19);assert.equal(await id(p,'a-input').textContent(),'interact');
  await id(p,'file-a').setInputFiles(tampered);
  await p.waitForFunction(()=>document.querySelector('#ri-status').textContent.includes('Hash de entrada da cápsula não confere'));
  assert.match(await id(p,'a-meta').textContent(),/Cápsula verificada/);

  if(portable){
   const pp=await browser.newPage({offline:true});
   await pp.goto(pathToFileURL(portable).href);
   await pp.waitForFunction('globalThis.OficinaPortable!==undefined');
   const changes=new Map(input.events.map(e=>[e.frame,e.keys.reduce((n,k)=>n|MASKS[k],0)]));
   let mask=0;const keys=Array.from({length:200},(_,i)=>mask=changes.get(i)??mask);
   const capture=await pp.evaluate(k=>OficinaPortable.replay(k),keys);
   await pp.close();
   const portableOut=path.join(temp,'portable.json');
   await fs.writeFile(portableOut,JSON.stringify(capture));await file(p,'b',portableOut);
   assert.match(await id(p,'b-meta').textContent(),/Portátil · 60 FPS · seed não registrada/);
   await seek(p,19);
   const frame=JSON.parse(await id(p,'b-frame').textContent());
   assert.equal(frame.state.events[0].actor,'keeper');
   assert.equal(typeof frame.rgba,'number');
   assert.equal(typeof frame.pcm,'number');
  }
  await file(p,'b',path.join(restored,'telemetry.json'));
  await seek(p,7);
  assert.match(await id(p,'b-message').textContent(),/Não há registro/);
  await id(p,'next').click();assert.equal(await tick(p),8);
  assert.equal(JSON.parse(await id(p,'b-frame').textContent()).state.frame,8);
  assert.match(await id(p,'b-meta').textContent(),/primary/);
  await id(p,'clear-b').click();assert(await id(p,'comparison').isHidden());
  assert.deepEqual(network,[]);assert.deepEqual(errors,[]);
  await p.close();
  const mobile=await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true,offline:true});
  await mobile.goto(pathToFileURL(ex).href);
  await file(mobile,'a',left);await id(mobile,'next').tap();
  assert.equal(await tick(mobile),1);assert(await mobile.evaluate('document.documentElement.scrollWidth===innerWidth'));
  await mobile.close();
  console.log(JSON.stringify({genuine_native_frames:200,seed:73,events_and_input:true,playback_rates:[.25,4],
    divergence_at:120,capsule_hashes:true,actual_checkpoint_offset:8,genuine_portable_frames:portable?200:0,touch_emulated:true,offline:true}));
 }finally{if(browser)await browser.close();await fs.rm(temp,{recursive:true,force:true})}
})().catch(e=>{console.error(e);process.exitCode=1});
