'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const os = require('node:os');
const {createHash} = require('node:crypto');
const {pathToFileURL} = require('node:url');
const {spawnSync} = require('node:child_process');
const {chromium} = require('playwright');
const ROOT = path.resolve(__dirname, '..');
const ENGINE = path.resolve(process.argv[2] || 'build/engine');
const hash = data => createHash('sha256').update(data).digest('hex');
const file = (name,buffer) => ({name,mimeType:'application/json',buffer});
const encode = x => Buffer.from(JSON.stringify(x));
const invoke = (cmd,args,input) => {
  const reply = spawnSync(cmd,args,{encoding:'utf8',input,timeout:18000});
  assert(reply.status !== null, String(reply.error));
  return reply;
};

(async () => {
  const errors = [], networking = [];
  const temp = await fs.mkdtemp(path.join(os.tmpdir(),'mossrail-collab-handoff-'));
  let browser;
  try {
    const project = path.join(temp,'project');
    await fs.mkdir(project);
    await fs.mkdir(path.join(project,'rooms'));
    const relative = 'rooms/cena.json';
    const scene = path.join(project,relative);
    const original = encode({version:1,nodes:[{id:'Onça',local:{position:[0,0]}}]});
    await fs.writeFile(scene,original);
    const rev = hash(original);
    const policy = path.join(temp,'policy.json');
    await fs.writeFile(policy,encode({schema:'mossrail.access-policy/v1',
      rules:['editor-um','editor-dois'].map(actor=>({project:'mundo',actor,directories:['rooms'],
        operations:['set_local'],tools:['scene.apply','scene.history']}))}));
    const pin = hash(await fs.readFile(ENGINE));
    const base = ['--workspace',project,'--engine',ENGINE,'--engine-sha256',pin,
                  '--access-policy',policy,'--project-id','mundo'];
    const run = (actor,request,commit) => {
      const r = invoke('python3',[path.join(ROOT,'tools/mossrail_collab_handoff.py'),...base,
        '--session-actor',actor,...(commit?['--commit']:[]),request]);
      assert.equal(r.stderr,'',r.stderr);
      const receipt = JSON.parse(r.stdout);
      assert.equal(receipt.schema,'mossrail.editor-edit-result/v1');
      assert.equal(r.status===0,receipt.ok);
      return {receipt,raw:Buffer.from(r.stdout)};
    };
    browser = await chromium.launch({executablePath:process.env.CHROMIUM||undefined,
      args:['--no-sandbox','--no-zygote','--disable-gpu']});
    const start = async (label,isMobile,changed) => {
      const page = await browser.newPage({offline:true,acceptDownloads:true,
        viewport:isMobile?{width:390,height:820}:{width:1200,height:820},isMobile,hasTouch:isMobile});
      page.setDefaultTimeout(8500);
      page.on('request',r=>{if(/^https?:/.test(r.url())) networking.push(r.url());});
      page.on('pageerror',e=>errors.push(e.message));
      await page.goto(pathToFileURL(path.join(ROOT,'tools/scene-editor.html')).href);
      const activate = locator=>isMobile ? locator.tap() : locator.click();
      await activate(page.locator('.file-menu summary').getByText('Ferramentas',{exact:true}));
      await activate(page.locator('#scene-open-collab-handoff'));
      const get = k => page.locator('#collab-handoff-'+k);
      const prepare = async (bytes,revision) => {
        await get('scene').setInputFiles(file('cena.json',bytes));
        await get('path').fill(relative);
        await get('revision').fill(revision);
        await activate(get('pin'));
      };
      const stage = async (bytes,revision) => {
        await prepare(bytes,revision);
        await get('node').selectOption('Onça');
        await get('field').selectOption('position');
        await get('x').fill(String(changed)); await get('y').fill('7');
        await activate(get('queue'));
        const wait = page.waitForEvent('download');
        await activate(get('download'));
        const download = await wait;
        const filename = path.join(temp,label+'.json');
        await download.saveAs(filename);
        const body = JSON.parse(await fs.readFile(filename,'utf8'));
        assert.deepEqual(body,{schema:'mossrail.editor-edit/v1',path:relative,
          expected_revision:revision,operations:[{op:'set_local',id:'Onça',local:{position:[changed,7]}}]});
        return filename;
      };
      return {get,page,prepare,stage,read:async raw=>{
        await get('receipt').setInputFiles(file('resultado.json',raw));
        await activate(get('read-receipt'));
      }};
    };
    const a = await start('a',false,12);
    const b = await start('b',true,33);
    await b.prepare(original,'0'.repeat(64));
    await b.page.waitForFunction(()=>document.querySelector('#collab-handoff-status').textContent.includes('não confere'));
    assert(await b.get('download').isDisabled());
    const requestA=await a.stage(original,rev), requestB=await b.stage(original,rev);
    const dry = run('editor-um',requestA,false);
    assert.equal(dry.receipt.result.dry_run,true);
    assert.deepEqual(await fs.readFile(scene),original);
    await a.read(dry.raw);
    await a.page.waitForFunction(()=>document.querySelector('#collab-handoff-receipt-status').textContent.includes('apenas a prévia'));
    const first = run('editor-um',requestA,true);
    assert.equal(first.receipt.result.actor,'editor-um');
    await a.read(first.raw);
    await a.page.waitForFunction(()=>document.querySelector('#collab-handoff-receipt-status').textContent.includes('declara transação'));
    await a.read(encode({schema:'mossrail.editor-edit-result/v1',ok:false,
      diagnostic:{code:'MR_PATH',message:'<img src=x onerror=alert(1)>'}}));
    await a.page.waitForFunction(()=>document.querySelector('#collab-handoff-receipt-status').textContent.includes('MR_PATH'));
    assert.equal(await a.get('receipt-status').locator('img').count(),0);
    assert(!String(await a.get('receipt-status').textContent()).includes('alert(1)'));
    const edited = await fs.readFile(scene);
    assert.deepEqual(JSON.parse(edited).nodes[0].local.position,[12,7]);
    const conflict = run('editor-dois',requestB,true);
    assert.equal(conflict.receipt.diagnostic.code,'MR_CONFLICT');
    assert.equal(conflict.receipt.diagnostic.current_revision,hash(edited));
    await b.read(conflict.raw);
    await b.page.waitForFunction(()=>/conflito|MR_CONFLICT|desatualiz/i.test(document.querySelector('#collab-handoff-receipt-status').textContent));
    assert.deepEqual(await fs.readFile(scene),edited);
    const fresh = await b.stage(edited,hash(edited));
    const second = run('editor-dois',fresh,true);
    assert.equal(second.receipt.result.actor,'editor-dois');
    assert.deepEqual(JSON.parse(await fs.readFile(scene,'utf8')).nodes[0].local.position,[33,7]);
    const history = invoke(path.join(ROOT,'mossrail'),[...base,'--session-actor','editor-dois','rpc'],
      JSON.stringify({jsonrpc:'2.0',id:1,method:'scene.history',params:{path:relative}})+'\n');
    assert.equal(history.status,0,history.stderr);
    assert.equal(JSON.parse(history.stdout).result.total,2);
    assert.deepEqual(networking,[]);
    assert.deepEqual(errors,[]);
    console.log('Editor handoff: actual offline editor, desktop and touch emulation, host dry run, two attributed writes, stale revision refusal and fresh rebase.');
  } finally {
    if(browser) await browser.close();
    await fs.rm(temp,{recursive:true,force:true});
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
