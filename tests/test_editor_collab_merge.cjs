'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const os=require('node:os');
const path=require('node:path');
const crypto=require('node:crypto');
const {pathToFileURL}=require('node:url');
const {spawnSync}=require('node:child_process');
const {chromium}=require('playwright');
const ROOT=path.resolve(__dirname,'..');
const digest=v=>crypto.createHash('sha256').update(v).digest('hex');
const ascii=v=>JSON.stringify(v).replace(/[\u007f-\uffff]/g,c=>'\\u'+c.charCodeAt(0).toString(16).padStart(4,'0'));
const canon=v=>Array.isArray(v)?'['+v.map(canon).join(',')+']':v&&typeof v==='object'?
 '{'+Object.keys(v).sort().map(k=>ascii(k)+':'+canon(v[k])).join(',')+'}':ascii(v);
const MARKUP='<img src="https://mossrail.invalid/no-script" onerror="alert(1)">';
const raw=(name,val)=>({name,mimeType:'application/json',
                        buffer:Buffer.isBuffer(val)?val:Buffer.from(JSON.stringify(val))});

function run(cmd,args,opts={}){
 const p=spawnSync(cmd,args,{encoding:'utf8',timeout:15000,...opts});
 assert(!p.error,String(p.error));
 return p;
}
async function treeIdentity(root){
 const output={};
 async function walk(dir, rel=''){
  for(const entry of await fs.readdir(dir,{withFileTypes:true})){
   const label=rel+entry.name;
   const item=path.join(dir,entry.name);
   if(entry.isDirectory())await walk(item,label+'/');
   else {
    assert(entry.isFile(),'fixture should contain only regular files and directories');
    output[label]=digest(await fs.readFile(item));
   }
  }
 }
 await walk(root);
 return output;
}
async function fallbackBrowser(){
 return chromium.launch({executablePath:process.env.CHROMIUM||'/tmp/mossrail-select-chromium',
                         args:['--no-sandbox','--no-zygote','--disable-gpu']});
}
(async()=>{
 const temp=await fs.mkdtemp(path.join(os.tmpdir(),'mossrail-mergeditor-'));
 let browser;
 try{
  const repo=path.join(temp,'project.git'), home=path.join(temp,'home');
  await fs.mkdir(home);
  const env={PATH:process.env.PATH,HOME:home,GIT_CONFIG_NOSYSTEM:'1',GIT_CONFIG_GLOBAL:'/dev/null',LC_ALL:'C.UTF-8',
   GIT_AUTHOR_NAME:'Test Fixture',GIT_COMMITTER_NAME:'Test Fixture',GIT_AUTHOR_EMAIL:'fixture@example.invalid',
   GIT_COMMITTER_EMAIL:'fixture@example.invalid',GIT_AUTHOR_DATE:'2024-01-01T00:00:00+00:00',
   GIT_COMMITTER_DATE:'2024-01-01T00:00:00+00:00'};
  function git(args,input){
   const p=run('git',['-C',temp,'-c','core.hooksPath=/dev/null',...args],{env,input});
   assert.equal(p.status,0,p.stderr||p.stdout);
   return p.stdout.trim();
  }
  git(['init','--bare','--object-format=sha1','--initial-branch=main',repo]);
  const inRepo=(...args)=>['--git-dir='+repo,...args];
  const blob=value=>git(inRepo('hash-object','-w','--stdin'),value+'\n');
  function commit(entries, parent, label){
   const tree=git(inRepo('mktree'),Object.entries(entries).map(([f,b])=>`100644 blob ${b}\t${f}\n`).join(''));
   return git(inRepo('commit-tree',tree,...(parent?['-p',parent]:[]),'-m',label));
  }
  const pa='cena-alfa.txt', pb='cena-bravo.txt', pc='intersecao.txt';
  const bytesA='private-content-a'; const bytesB='private-content-b';
  const baseTree={[pa]:blob(bytesA),[pb]:blob(bytesB),[pc]:blob('common-ancestor')};
  const base=commit(baseTree,null,'Base');
  const local=commit({...baseTree,[pa]:blob('local-changed'),[pc]:blob('local-conflict')},base,'Local');
  const incoming=commit({...baseTree,[pb]:blob('incoming-changed'),[pc]:blob('incoming-conflict')},base,'Incoming');
  git(inRepo('update-ref','refs/heads/main',base));
  git(inRepo('update-ref','refs/heads/mossrail/review',local));
  const prior=await treeIdentity(repo);
  function plan(paths){
   const p=run(path.join(ROOT,'mossrail'),
    ['--workspace',repo,'collab','merge-plan','--branch','review','--base',base,'--local',local,
     '--incoming',incoming,...paths.flatMap(f=>['--path',f])]);
   assert([0,1].includes(p.status),p.stderr||p.stdout);
   const value=JSON.parse(p.stdout);
   const {plan_sha256,...statement}=value;
   assert.match(plan_sha256,/^[0-9a-f]{64}$/);
   assert.equal(digest(canon(statement)),plan_sha256,'CLI plan hash must be reproducible');
   assert(!p.stdout.includes(bytesA)&&!p.stdout.includes(bytesB),'raw blobs must not be in the plan');
   return value;
  }
  const disjoint=plan([pa,pb]);
  const overlap=plan([pa,pb,pc]);
  assert.equal(disjoint.conflicts,0);
  assert.equal(overlap.conflicts,1);
  assert.equal(overlap.blocked,0);
  assert.equal(overlap.ref,'refs/heads/mossrail/review');
  assert.deepEqual(await treeIdentity(repo),prior,'planning changed refs or produced objects');

  browser=await fallbackBrowser();
  const page=await browser.newPage({viewport:{width:420,height:850},hasTouch:true,isMobile:true,
   offline:true,acceptDownloads:true});
  page.setDefaultTimeout(9000);
  const requests=[],errors=[],popups=[],dialogs=[],sockets=[];
  page.on('request',r=>{if(/^https?:/i.test(r.url()))requests.push(r.url());});
  page.on('pageerror',e=>errors.push(e.message));
  page.on('dialog',async d=>{dialogs.push(d.message());await d.dismiss();});
  page.on('popup',async p=>{popups.push(p.url());await p.close();});
  page.on('websocket',s=>sockets.push(s.url()));
  await page.goto(pathToFileURL(path.join(ROOT,'tools/scene-editor.html')).href);
  const store=()=>page.evaluate(()=>Object.keys(localStorage).sort().map(k=>[k,localStorage.getItem(k)]));
  const beforeStorage=await store();
  const menu=page.locator('.file-menu summary').getByText('Ferramentas',{exact:true});
  await menu.tap();await page.locator('#scene-open-collab-review').tap();
  const loc=k=>page.locator('#collab-review-'+k);
  const report=async()=>JSON.parse(await loc('report').textContent());
  async function inspect(name,value,expected){
   await loc('receipt').setInputFiles(raw(name,value));
   await loc('inspect').tap();
   await page.waitForFunction(
    fragment=>document.querySelector('#collab-review-status').textContent.includes(fragment),expected);
  }
  await inspect('disjunto.json',disjoint,'SHA-256 do plano confere');
  let shown=await report();
  assert.equal(shown.kind,'git-merge-plan');
  assert.equal(shown.authenticated,false);
  assert.equal(shown.hash_matches,true);
  assert.equal(shown.shape_matches,true);
  assert.equal(shown.ref,'refs/heads/mossrail/review');
  assert.deepEqual([shown.base_oid,shown.local_oid,shown.incoming_oid],[base,local,incoming]);
  assert.equal(shown.conflicts,0);
  assert.deepEqual(Object.fromEntries(shown.rows.map(x=>[x.path,x.decision])),{[pa]:'local-only',[pb]:'incoming-only'});

  await inspect('conflito.json',overlap,'Conflitos: 1');
  shown=await report();
  assert.equal(shown.conflicts,1);
  assert.equal(shown.blocked,0);
  assert.equal(shown.authenticated,false);
  assert.equal(shown.hash_matches,true);
  assert.equal(shown.shape_matches,true);
  assert.equal(shown.plan_sha256,overlap.plan_sha256);
  assert.deepEqual(shown.rows.map(x=>x.path).sort(),[pa,pb,pc].sort());
  assert.match(shown.status,/não autenticado; nenhuma alteração é aplicada/i);
  const pending=page.waitForEvent('download');await loc('download').tap();
  const download=await pending;
  const text=await fs.readFile(await download.path(),'utf8');
  assert.deepEqual(JSON.parse(text),shown);
  assert(!text.includes(bytesA)&&!text.includes(bytesB));

  const changed={...overlap,incoming_oid:base};
  await inspect('hash-alterado.json',changed,'SHA-256 do plano não confere');
  assert.equal((await report()).hash_matches,false);
  assert.equal((await report()).authenticated,false);
  const forged=structuredClone(overlap);
  forged.rows.find(x=>x.path===pc).decision='unchanged';
  forged.conflicts=0;
  delete forged.plan_sha256;
  forged.plan_sha256=digest(canon(forged));
  await inspect('decisao-recalculada.json',forged,'não correspondem às entradas');
  assert.equal((await report()).hash_matches,true);
  assert.equal((await report()).shape_matches,false);
  assert.equal((await report()).authenticated,false);
  const extra={...overlap,instruction:MARKUP,secret:'untrusted-opaque'};
  await inspect('campo-html.json',extra,'fora do contrato');
  assert.equal(await loc('report').textContent(),'');
  assert(await loc('download').isDisabled());
  assert.equal(await page.locator('#collab-review img,#collab-review a,#collab-review script').count(),0);
  assert(!((await page.locator('#collab-review').textContent()).includes('mossrail.invalid')));
  await inspect('duplicado.json',Buffer.from(JSON.stringify(overlap).replace(/^\{/,'{"schema":"duplicate",')),
    'Chaves JSON repetidas');
  assert(await loc('download').isDisabled());
  await loc('close').tap();
  assert(await menu.evaluate(el=>el===document.activeElement));
  assert.deepEqual(await store(),beforeStorage);
  assert.equal(git(inRepo('rev-parse','refs/heads/mossrail/review')),local);
  assert.deepEqual(await treeIdentity(repo),prior,'editor or planner mutated the bare repo');
  for(const observed of [requests,sockets,errors,popups,dialogs])assert.deepEqual(observed,[]);
  console.log(JSON.stringify({actual_cli:true,actual_editor:true,disjoint_and_conflict:true,
    canonical_hash_and_tamper:true,readonly_bare_repo:true,inert_and_sanitized:true,
    no_http_or_websocket:true,touch_emulated:true}));
 }finally{
  if(browser)await browser.close();
  await fs.rm(temp,{recursive:true,force:true});
 }
})().catch(e=>{console.error(e);process.exitCode=1});
