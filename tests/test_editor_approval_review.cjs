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
const OPERATOR='mossrail.approval-operator/v1';
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const ascii=v=>JSON.stringify(v).replace(/[\u007f-\uffff]/g,c=>'\\u'+c.charCodeAt(0).toString(16).padStart(4,'0'));
const canon=v=>Array.isArray(v)?'['+v.map(canon).join(',')+']':v&&typeof v==='object'?
 '{'+Object.keys(v).sort().map(k=>ascii(k)+':'+canon(v[k])).join(',')+'}':ascii(v);
const raw=(name,val)=>({name,mimeType:'application/json',buffer:Buffer.isBuffer(val)?val:Buffer.from(JSON.stringify(val))});
const MARKUP='<img src="https://mossrail.invalid/no-network" onerror="alert(1)">';
async function buildReceipt(temp,project,original){
 const binary=path.resolve(process.argv[2]||'build/engine');
 const policy=path.join(temp,'policy.json'),request=path.join(temp,'request.json');
 const rule={project:'demo-world',actor:'alice',tools:['scene.apply'],directories:['rooms'],operations:['remove']};
 await fs.writeFile(policy,JSON.stringify({schema:'mossrail.access-policy/v1',rules:[rule]}),{mode:0o600});
 await fs.writeFile(request,JSON.stringify({
  path:'rooms/cena.json',expected_revision:sha(original),operations:[{op:'remove',id:'B'}]
 }),{mode:0o600});
 const p=spawnSync(path.join(ROOT,'mossrail'),['--workspace',project,'--engine',binary,'collab','approval',
  '--policy',policy,'--project-id','demo-world','--actor','alice','--method','scene.apply','--request',request],
  {encoding:'utf8',timeout:18000});
 assert.equal(p.status,0,p.stderr||p.stdout||String(p.error));
 return JSON.parse(p.stdout);
}

(async()=>{
 const temp=await fs.mkdtemp(path.join(os.tmpdir(),'mossrail-approval-review-'));
 let browser;
 try{
  const project=path.join(temp,'project'),rooms=path.join(project,'rooms'),scene=path.join(rooms,'cena.json');
  const original=Buffer.from(JSON.stringify({version:1,nodes:[{id:'A'},{id:'B'}]}));
  await fs.mkdir(rooms,{recursive:true});await fs.writeFile(scene,original);
  const receipt=await buildReceipt(temp,project,original);
  assert.equal(receipt.schema,OPERATOR);
  assert.equal(receipt.review.before,sha(original));
  assert.equal(receipt.review.effect.nodes.removed,1);
  assert.deepEqual(receipt.review.effect.operation_details,[{op:'remove',id:'B'}]);
  assert.equal(receipt.issued,false);
  const namesBefore=await fs.readdir(project);
  const bin=process.env.CHROMIUM||'/tmp/mossrail-select-chromium';
  browser=await chromium.launch({executablePath:bin,args:['--no-sandbox','--no-zygote','--disable-gpu']});
  const page=await browser.newPage({viewport:{width:420,height:850},hasTouch:true,isMobile:true,
                                   offline:true,acceptDownloads:true});
  page.setDefaultTimeout(8500);
  const network=[],errors=[],dialogs=[],popups=[],websockets=[];
  page.on('request',r=>{if(/^https?:/i.test(r.url()))network.push(r.url());});
  page.on('websocket',s=>websockets.push(s.url()));
  page.on('pageerror',e=>errors.push(e.message));
  page.on('dialog',async d=>{dialogs.push(d.message());await d.dismiss();});
  page.on('popup',p=>{popups.push(p.url());p.close();});
  await page.goto(pathToFileURL(path.join(ROOT,'tools/scene-editor.html')).href);
  const menu=page.locator('.file-menu summary').getByText('Ferramentas',{exact:true});
  const loc=k=>page.locator('#collab-review-'+k);
  const status=loc('status'), output=loc('report');
  const report=async()=>JSON.parse(await output.textContent());
  const storage=()=>page.evaluate(()=>Object.keys(localStorage).sort().map(k=>[k,localStorage.getItem(k)]));
  const initialStorage=await storage();
  await menu.tap();await page.locator('#scene-open-collab-review').tap();
  await loc('project').fill('Projeto - QA');
  async function inspect(name,data,expected){
   await loc('receipt').setInputFiles(raw(name,data));
   await loc('inspect').tap();
   await page.waitForFunction(substr=>document.querySelector('#collab-review-status').textContent.includes(substr),expected);
   return status.textContent();
  }
  await inspect('revisao.json',receipt,'SHA-256 da revisão confere');
  let data=await report();
  assert.equal(data.kind,'approval-operator-review');
  assert.equal(data.project_label,'Projeto - QA');
  assert.equal(data.authenticated,false);
  assert.equal(data.issued_claim,false);
  assert.equal(data.hash_matches,true);
  assert.deepEqual(data.revisions,{before:receipt.review.before,after:receipt.review.after});
  assert.equal(data.path,'rooms/cena.json');
  assert.equal(data.effect.nodes.removed,1);
  assert(!Object.hasOwn(data.effect,'operation_details'));
  assert.match(data.status,/não concede aprovação nem aplica alterações/i);
  const waiting=page.waitForEvent('download');await loc('download').tap();
  const download=await waiting;
  const downloaded=JSON.parse(await fs.readFile(await download.path(),'utf8'));
  assert(!Object.hasOwn(downloaded.effect,'operation_details'));
  assert.deepEqual(downloaded,data);

  // An untrusted report can claim issuance; the review hash is not authorization.
  const claimed={...receipt,issued:true,expires_at:1700000000};
  await inspect('emissao-declarada.json',claimed,'declara emissão');
  data=await report();
  assert.equal(data.issued_claim,true);
  assert.equal(data.authenticated,false);
  assert.match(data.status,/não concede aprovação/i);

  // A markup-shaped string in an affected node is data; export only its count.
  const inert=structuredClone(receipt);
  inert.review.effect.affected_nodes=[MARKUP];
  inert.review.effect.operation_details=[{op:'remove',id:MARKUP}];
  inert.review_sha256=sha(canon(inert.review));
  await inspect('inofensivo.json',inert,'SHA-256 da revisão confere');
  data=await report();
  assert.equal(data.effect.affected_nodes_listed,1);
  assert(!Object.hasOwn(data.effect,'operation_details'));
  assert(!JSON.stringify(data).includes('mossrail.invalid'));
  const sanitizedPending=page.waitForEvent('download');await loc('download').tap();
  const sanitized=await fs.readFile(await (await sanitizedPending).path(),'utf8');
  assert(!sanitized.includes('operation_details'));
  assert(!sanitized.includes('mossrail.invalid'));
  assert.deepEqual(JSON.parse(sanitized),data);
  assert.equal(await page.locator('#collab-review img, #collab-review a, #collab-review script').count(),0);

  // Display a mismatch, never authenticate, and reject unexpected fields/paths.
  const tampered=structuredClone(receipt);
  tampered.review.after='9'.repeat(64);
  await inspect('adulterado.json',tampered,'SHA-256 da revisão não confere');
  assert.equal((await report()).hash_matches,false);
  assert.equal((await report()).authenticated,false);
  const extra={...receipt,approval_key:'never-show-this-secret'};
  await inspect('extra.json',extra,'fora do contrato');
  assert.equal(await output.textContent(),'');assert(await loc('download').isDisabled());
  const wrongPath=structuredClone(receipt);wrongPath.review.path='../credentials.json';
  await inspect('travessia.json',wrongPath,'fora do contrato');
  assert.equal(await output.textContent(),'');assert(await loc('download').isDisabled());
  await inspect('duplicado.json', Buffer.from(JSON.stringify(receipt).replace(/^\{/,'{"ok":true,')),'Chaves JSON repetidas');
  assert.equal(await output.textContent(),'');assert(await loc('download').isDisabled());
  await inspect('malformado.json',Buffer.from('{not JSON!'),'JSON inválido');
  assert.equal(await output.textContent(),'');assert(await loc('download').isDisabled());
  await loc('close').tap();
  assert(await menu.evaluate(e=>e===document.activeElement));
  assert.deepEqual(await storage(),initialStorage);
  assert.deepEqual(await fs.readFile(scene),original);
  assert.deepEqual(await fs.readdir(project),namesBefore);
  for(const seen of [network,websockets,errors,dialogs,popups])assert.deepEqual(seen,[]);
  console.log(JSON.stringify({actual_editor:true,actual_operator_report:true,offline:true,touch_emulated:true,
    inert_claim_and_integrity:true,malformed_extra_path_duplicate_refused:true,
    sanitized_download:true,raw_operation_details_omitted:true,source_and_browser_storage_unchanged:true}));
 }finally{
  if(browser)await browser.close();
  await fs.rm(temp,{recursive:true,force:true});
 }
})().catch(e=>{console.error(e);process.exitCode=1});
