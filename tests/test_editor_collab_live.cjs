'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const os=require('node:os');
const path=require('node:path');
const crypto=require('node:crypto');
const {spawn}=require('node:child_process');
const {chromium}=require('playwright');

const ROOT=path.resolve(__dirname,'..');
const ENGINE=path.resolve(process.argv[2]||'build/engine');
const REL='rooms/demo.json';
const digest=v=>crypto.createHash('sha256').update(v).digest('hex');
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const json=v=>JSON.stringify(v);
const ACTORS=['alice','bruno'];
const tokens=ACTORS.map(()=>crypto.randomBytes(32).toString('hex'));

function startHost(args){
 const proc=spawn('python3',[path.join(ROOT,'tools/mossrail_collab_live.py'),...args],
                  {stdio:['ignore','pipe','pipe']});
 let out='',err='',done=false;
 proc.stderr.setEncoding('utf8');proc.stderr.on('data',chunk=>{if(err.length<32768)err+=chunk});
 proc.stdout.setEncoding('utf8');
 const ready=new Promise((resolve,reject)=>{
  const timer=setTimeout(()=>settle(Error('Live host startup timed out: '+err)),20000);
  function settle(error,value){
   if(done)return;
   done=true;clearTimeout(timer);
   if(error)reject(error);else resolve(value);
  }
  proc.on('error',settle);
  proc.on('exit',(code,signal)=>settle(Error('Live host quit before startup: '+code+'/'+signal+' '+err)));
  proc.stdout.on('data',chunk=>{
   if(done)return;
   out+=chunk;
   if(out.length>65536){settle(Error('Unexpected live host handshake size'));return;}
   const n=out.indexOf('\n'); if(n<0)return;
   try{
    const line=JSON.parse(out.slice(0,n));
    const u=new URL(line.url);
    assert.equal(u.protocol,'http:');
    assert.equal(u.hostname,'127.0.0.1');
    assert(u.port&&/^[0-9]+$/.test(u.port));
    assert.equal(u.search,'');assert.equal(u.hash,'');
    settle(null,u);
   }catch(error){settle(error);}
  });
 });
 return {proc,ready,stderr:()=>err};
}
async function stopHost(proc){
 if(!proc||proc.exitCode!==null||proc.signalCode!==null)return;
 const ended=new Promise(resolve=>proc.once('exit',resolve));
 proc.kill('SIGTERM');
 await Promise.race([ended,delay(1800)]);
 if(proc.exitCode===null&&proc.signalCode===null){proc.kill('SIGKILL');await ended;}
}
async function eventually(test, label, ms=12000){
 const start=Date.now();
 let last;
 while(Date.now()-start<ms){
  last=await test();
  if(last)return last;
  await delay(50);
 }
 throw Error('Timed out waiting for '+label);
}
function noToken(value){
 const text=typeof value==='string'?value:json(value);
 for(const token of tokens)assert(!text.includes(token),'A lane credential crossed the wrong boundary');
}
function bind(page,touch,origin){
 const seen=[], responses=[], errors=[], dialogs=[], sockets=[], popups=[];
 page.on('request',r=>seen.push({url:r.url(),method:r.method(),body:r.postData()??''}));
 page.on('response',r=>responses.push({url:r.url(),status:r.status(),body:r.request().postData()??''}));
 page.on('pageerror',e=>errors.push(e.message));
 page.on('dialog',async d=>{dialogs.push(d.message());await d.dismiss();});
 page.on('websocket',w=>sockets.push(w.url()));
 page.on('popup',async p=>{popups.push(p.url());await p.close();});
 const use=l=>touch?l.tap():l.click();
 const loc=name=>page.locator('#collab-live-'+name);
 const menu=page.locator('.file-menu summary').getByText('Ferramentas',{exact:true});
 const text=async name=>((await loc(name).textContent())??'');
 const expectText=(name,pattern,ms)=>eventually(async()=>{
  const s=await text(name);
  return pattern.test(s)?s:false;
 },name+': '+pattern,ms);
 return {page,touch,origin,seen,responses,errors,dialogs,sockets,popups,use,loc,text,expectText,
  async open(){await use(menu);await use(page.locator('#scene-open-collab-live'));await page.locator('#collab-live').waitFor({state:'visible'});},
  async connect(token){await loc('token').fill(token);await use(loc('connect'));},
  async stage(x,y){
   const n=loc('node');
   if(await n.evaluate(el=>el instanceof HTMLSelectElement))await n.selectOption('Planície');
   else await n.fill('Planície');
   await loc('x').fill(String(x));await loc('y').fill(String(y));
   await use(loc('stage'));
   await eventually(async()=>!(await loc('apply').isDisabled()),'applicable staged update');
  },
  async privacy(){
   noToken(this.seen);
   for(const row of this.seen){
    assert.equal(new URL(row.url).origin,origin,'unexpected request from collaboration editor');
    noToken(row.body);
   }
   noToken(page.url());
   noToken(await page.context().storageState());
   noToken(await page.evaluate(async()=>{
    const dump = storage => Object.keys(storage).map(k=>[k,storage.getItem(k)]);
    return {local:dump(localStorage),session:dump(sessionStorage),cookie:document.cookie,
            idb:(await indexedDB.databases?.())??[],cache:(await globalThis.caches?.keys())??[],
            dom:document.body.innerText,url:location.href};
   }));
   for(const list of [errors,dialogs,sockets,popups])assert.deepEqual(list,[]);
  }
 };
}

(async()=>{
 const temp=await fs.mkdtemp(path.join(os.tmpdir(),'mossrail-live-chromium-'));
 let browser,host;
 try{
  const project=path.join(temp,'project'),scenes=path.join(project,'rooms'),scene=path.join(project,REL);
  const policy=path.join(temp,'policy.json'),lanes=path.join(temp,'lanes.json');
  const initial=Buffer.from(json({version:1,nodes:[{id:'Planície',local:{position:[0,0]}},
                                                      {id:'Marco',local:{position:[3,8]}}]}));
  await fs.mkdir(scenes,{recursive:true});
  await fs.writeFile(scene,initial);
  const methods=['scene.inspect','scene.query','scene.apply','scene.history'];
  await fs.writeFile(policy,json({schema:'mossrail.access-policy/v1',rules:ACTORS.map(actor=>
   ({project:'world',actor,tools:methods,directories:['rooms'],operations:['set_local']}))}),{mode:0o600});
  await fs.writeFile(lanes,json({schema:'mossrail.live-lanes/v1',
   lanes:ACTORS.map((actor,i)=>({actor,token_sha256:digest(tokens[i])}))}),{mode:0o600});
  const pin=digest(await fs.readFile(ENGINE));
  host=startHost(['--workspace',project,'--policy',policy,'--project-id','world','--lanes',lanes,
                  '--scene',REL,'--engine',ENGINE,'--pin',pin,'--port','0']);
  const url=await host.ready;
  browser=await chromium.launch({executablePath:process.env.CHROMIUM||'/tmp/mossrail-select-chromium',
                                 args:['--no-sandbox','--no-zygote','--disable-gpu']});
  const aContext=await browser.newContext({viewport:{width:1220,height:760}});
  const bContext=await browser.newContext({viewport:{width:420,height:850},hasTouch:true,isMobile:true});
  aContext.setDefaultTimeout(10000);bContext.setDefaultTimeout(10000);
  const a=bind(await aContext.newPage(),false,url.origin);
  const b=bind(await bContext.newPage(),true,url.origin);
  await Promise.all([a.page.goto(url.href),b.page.goto(url.href)]);
  await Promise.all([a.open(),b.open()]);
  const requestsBefore=a.seen.length+b.seen.length;
  await delay(2750); // Opening is inert, including longer than a poll interval.
  assert.equal(a.seen.length+b.seen.length,requestsBefore,'opening triggered HTTP before opt-in');
  assert.deepEqual(await fs.readFile(scene),initial);

  await Promise.all([a.connect(tokens[0]),b.connect(tokens[1])]);
  await Promise.all([a.expectText('observed',/alice/),b.expectText('observed',/bruno/)]);
  await Promise.all([a.stage(4,12),b.stage(9,17)]);
  assert.deepEqual(await fs.readFile(scene),initial,'staging was not read-only');
  const staleDraft=await b.text('draft');

  const position=async()=>JSON.parse(await fs.readFile(scene,'utf8')).nodes.find(n=>n.id==='Planície').local.position;
  await a.use(a.loc('apply'));
  await eventually(async()=>json(await position())==='[4,12]','first committed position');
  const writtenOnce=await fs.readFile(scene);
  assert.notDeepEqual(writtenOnce,initial);
  await b.expectText('observed',new RegExp(digest(writtenOnce)+' .*difere da base'),16000);
  assert.equal(await b.text('draft'),staleDraft,'poll silently rebased a pinned draft');
  assert.match(staleDraft,/posição 9, 17/);
  assert(!(await b.loc('apply').isDisabled()));
  await b.use(b.loc('apply'));
  await b.expectText('status',/^Conflito de revisão\./);
  assert(await b.loc('apply').isDisabled());
  assert(b.responses.some(r=>r.status===409&&JSON.parse(r.body).expected_revision===digest(initial)),
         'stale attempt was not explicitly denied by the live server');
  assert.deepEqual(await fs.readFile(scene),writtenOnce,'stale update overwrote first actor');

  await b.use(b.loc('refresh'));
  await b.expectText('status',/^Cena lida\./);
  await b.expectText('pinned',new RegExp(digest(writtenOnce)));
  assert(await b.loc('apply').isDisabled());
  assert.match(await b.text('draft'),/nenhuma/);
  await b.stage(9,17);
  await b.use(b.loc('apply'));
  await eventually(async()=>json(await position())==='[9,17]','second committed position after refresh');
  await a.expectText('observed',new RegExp(digest(await fs.readFile(scene))),16000);
  const final=JSON.parse(await fs.readFile(scene,'utf8'));
  assert.deepEqual(final.nodes.find(n=>n.id==='Marco').local.position,[3,8]);
  assert.equal(final.nodes.length,2);
  const finalBytes=await fs.readFile(scene);

  await Promise.all([a.use(a.loc('disconnect')),b.use(b.loc('disconnect'))]);
  await a.privacy();await b.privacy();noToken(host.stderr());
  assert.deepEqual(await fs.readFile(scene),finalBytes);
  const journalRoot=path.join(project,'.mossrail','scene-journal',digest(REL));
  const receipts=(await fs.readdir(journalRoot)).filter(f=>/^r-.*\.json$/.test(f)).sort();
  assert.equal(receipts.length,2,'there must be only two explicit commits');
  const history=await Promise.all(receipts.map(f=>fs.readFile(path.join(journalRoot,f),'utf8').then(JSON.parse)));
  assert.deepEqual(history.map(r=>r.actor),ACTORS);
  assert.equal(history[0].before,digest(initial));assert.equal(history[1].before,digest(writtenOnce));
  assert.equal(history[1].after,digest(finalBytes));
  noToken(history);
  console.log(json({embedded_editor:true,live_localhost:true,distinct_actors:true,touch_emulated:true,
   no_implicit_writes:true,stale_cas_refused_and_rebased:true,no_credentials_in_urls_bodies_or_storage:true,
   same_loopback_network_only:true,two_explicit_journal_entries:true}));
 }finally{
  if(browser)await browser.close();
  if(host)await stopHost(host.proc);
  await fs.rm(temp,{recursive:true,force:true});
 }
})().catch(e=>{console.error(e);process.exitCode=1});
