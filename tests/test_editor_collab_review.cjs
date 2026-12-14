'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const path=require('node:path');
const os=require('node:os');
const crypto=require('node:crypto');
const {pathToFileURL}=require('node:url');
const {spawnSync}=require('node:child_process');
const {chromium}=require('playwright');
const ROOT=path.resolve(__dirname,'..');
const digest=bytes=>crypto.createHash('sha256').update(bytes).digest('hex');
const wire=v=>Buffer.from(JSON.stringify(v));
const raw=(name,buf)=>({name,mimeType:'application/json',buffer:buf});
const exec=(file,args,opts={})=>{
 const r=spawnSync(file,args,{encoding:'utf8',...opts});
 assert.equal(r.status,0,r.stderr||r.stdout||String(r.error));
 return r.stdout.trim();
};
(async()=>{
 const temp=await fs.mkdtemp(path.join(os.tmpdir(),'mossrail-editor-collab-'));
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM||undefined,args:['--no-sandbox','--no-zygote','--disable-gpu']});
 try{
  const actor='<img src=x onerror=alert(1)>';
  const original=wire({version:1,nodes:[{id:'Onça',local:{position:[0,0]}}]});
  const source=path.join(temp,'cena.json');
  const ops=[{op:'set_local',id:'Onça',local:{position:[12,7]}}];
  await fs.writeFile(source,original);await fs.writeFile(path.join(temp,'ops.json'),wire(ops));
  const cli=(...args)=>exec(path.join(ROOT,'mossrail'),['--workspace',temp,'--engine',path.resolve(process.argv[2]||'build/engine'),...args]);
  const originalRepo=path.join(temp,'origin');
  await fs.mkdir(originalRepo);await fs.mkdir(path.join(temp,'home'));
  await fs.writeFile(path.join(originalRepo,'revisão.txt'),'início');
  const git=(where,...args)=>exec('git',['-C',where,'-c','core.hooksPath=/dev/null',...args],{
   env:{PATH:process.env.PATH,HOME:path.join(temp,'home'),GIT_CONFIG_NOSYSTEM:'1',GIT_CONFIG_GLOBAL:'/dev/null',LC_ALL:'C.UTF-8'}});
  git(originalRepo,'init','--object-format=sha1','--initial-branch=main');
  git(originalRepo,'add','--','revisão.txt');
  git(originalRepo,'-c','user.name=Editor','-c','user.email=editor@example.invalid','commit','-m','Baseline');
  const pin=git(originalRepo,'rev-parse','HEAD');
  // Clone into the scoped temporary workspace (no overlap with the scene journal).
  const clone=path.join(temp,'clone');git(temp,'clone','--no-hardlinks',originalRepo,clone);
  await fs.writeFile(path.join(clone,'revisão.txt'),'alterado');
  const gitReceipt=Buffer.from(exec(path.join(ROOT,'mossrail'),
   ['--workspace',clone,'collab','review','--commit',pin,'--branch','main','--path','revisão.txt']));
  const txReceipt=Buffer.from(cli('scene','apply','cena.json','--expected-revision',digest(original),'--actor',actor,'--ops','ops.json'));
  const revised=await fs.readFile(source);
  assert.notDeepEqual(revised,original);
  const page=await browser.newPage({viewport:{width:420,height:850},hasTouch:true,isMobile:true,offline:true,acceptDownloads:true});
  page.setDefaultTimeout(7500);
  const networking=[],errors=[],popups=[];
  page.on('request',req=>{if(/^https?:/.test(req.url()))networking.push(req.url())});
  page.on('pageerror',err=>errors.push(err.message));
  page.on('dialog',d=>{popups.push(d.message());d.dismiss()});
  await page.goto(pathToFileURL(path.join(ROOT,'tools/scene-editor.html')).href);
  if(process.env.MOSSRAIL_COLLAB_INJECT==='1'){
   await page.addScriptTag({path:path.join(ROOT,'tools/editor-collab-review.js')});
   await page.evaluate(()=>globalThis.MossrailEditorCollabReview.mount());
  }
  const menu=page.locator('.file-menu summary').getByText('Ferramentas',{exact:true});
  await menu.tap();await page.locator('#scene-open-collab-review').tap();
  const loc=k=>page.locator('#collab-review-'+k);
  const status=loc('status'), output=loc('report');
  const see=async expected=>page.waitForFunction(({s})=>document.getElementById('collab-review-status').textContent.includes(s),{s:expected});
  await loc('project').fill('Banco de Cena');
  await loc('receipt').setInputFiles(raw('aplicado.json',txReceipt));
  await loc('before').setInputFiles(raw('anterior.json',original));
  await loc('after').setInputFiles(raw('posterior.json',revised));
  await loc('inspect').tap();
  await see('Os dois arquivos correspondem');
  let report=JSON.parse(await output.textContent());
  assert.deepEqual(report.witnesses_match,{before:true,after:true});
  assert.equal(report.actor,actor);
  assert.equal(report.project_label,'Banco de Cena');
  assert.equal(report.path,'cena.json');
  assert.equal(report.authenticated,false);
  assert.equal(await output.locator('img').count(),0);
  assert.equal(await output.locator('a').count(),0);
  const downloading=page.waitForEvent('download');
  await loc('download').tap();
  const download=await downloading;
  assert.equal(download.suggestedFilename(),'mossrail-inspecao-local.json');
  assert.deepEqual(JSON.parse(await fs.readFile(await download.path(),'utf-8')),report);
  await loc('after').setInputFiles(raw('errado.json',original));await loc('inspect').tap();await see('não confere');
  assert.equal(JSON.parse(await output.textContent()).witnesses_match.after,false);

  await loc('receipt').setInputFiles(raw('git.json',gitReceipt));await loc('inspect').tap();await see('SHA-256 interno confere');
  report=JSON.parse(await output.textContent());
  assert.equal(report.commit,pin);
  assert.equal(report.branch_claim,'refs/heads/main');
  assert.equal(report.changes[0].path,'revisão.txt');
  assert.equal(report.changes[0].change,'modified');
  assert.equal(report.hash_matches,true);assert.equal(report.authenticated,false);
  const tampered=JSON.parse(gitReceipt);
  tampered.rows[0].change='unchanged';
  await loc('receipt').setInputFiles(raw('alterado.json',wire(tampered)));await loc('inspect').tap();await see('SHA-256 interno não confere');
  assert.equal(JSON.parse(await output.textContent()).hash_matches,false);
  const duplicate=Buffer.from(gitReceipt.toString().replace(/^\{/, '{"ok":true,'));
  await loc('receipt').setInputFiles(raw('repetido.json',duplicate));await loc('inspect').tap();await see('Chaves JSON repetidas');
  assert.equal(await output.textContent(),'');assert(await loc('download').isDisabled());

  await loc('receipt').setInputFiles(raw('plano.json',wire([{...ops[0],instruction:'não renderizar esta instrução',token:'not-for-export'}])));
  await loc('inspect').tap();await see('somente tipos');
  assert.deepEqual(JSON.parse(await output.textContent()).operations,{set_local:1});
  assert(!/(instruction|not-for-export)/.test(await output.textContent()));
  await loc('receipt').setInputFiles(raw('enorme.json',Buffer.alloc(600*1024,32)));
  await loc('inspect').tap();await see('acima do limite');
  assert(await loc('download').isDisabled());
  await loc('close').tap();assert(await menu.evaluate(e=>e===document.activeElement));
  assert.deepEqual(await fs.readFile(source),revised);
  assert.deepEqual(networking,[]);assert.deepEqual(errors,[]);assert.deepEqual(popups,[]);
  console.log(JSON.stringify({actual_editor:true,real_cli_git_and_transaction:true,canonical_hash:true,
   matching_and_mismatched_scene_witnesses:true,readonly:true,offline:true,touch_emulated:true,
   duplicate_and_big_refused:true,inert_display_and_filtered_export:true}));
 } finally{await browser.close();await fs.rm(temp,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1});
