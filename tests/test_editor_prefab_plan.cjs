'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const path=require('node:path');
const os=require('node:os');
const {pathToFileURL}=require('node:url');
const {spawnSync}=require('node:child_process');
const {chromium}=require('playwright');
const ROOT=path.resolve(__dirname,'..');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM||undefined,args:['--no-sandbox','--no-zygote','--disable-gpu']});
 const temp=await fs.mkdtemp(path.join(os.tmpdir(),'mossrail-prefab-plan-'));
 try{
 const base=path.join(temp,'base.json'),source=path.join(temp,'prefab.json');
 await fs.writeFile(base,JSON.stringify({version:1,nodes:[{id:'Pai',local:{position:[42,12]}}]})+'\n');
 await fs.writeFile(source,JSON.stringify({version:1,nodes:[{id:'Caixa',local:{position:[3,4]},collider2d:{box:[0,0,7,7]}}]})+'\n');
 const p=await browser.newPage({viewport:{width:1450,height:920},offline:true,acceptDownloads:true});
 p.setDefaultTimeout(9000);
 const errors=[];p.on('pageerror',e=>errors.push(e.message));
 await p.goto(pathToFileURL(path.join(ROOT,'tools/scene-editor.html')).href);
 await p.locator('.file-menu summary').getByText('Editar',{exact:true}).click();
 await p.locator('#prefab-plan-open').click();
 const id=s=>p.locator('#prefab-plan-'+s);
 await id('base').setInputFiles(base);await id('source').setInputFiles(source);
 await id('id').fill('Casa');await id('parent').fill('Pai');
 await id('source-path').fill('../fora.json');await id('add').click();
 await p.waitForFunction(()=>document.getElementById('prefab-plan-status').textContent.includes('caminho relativo'));
 await id('source-path').fill('prefab.json');await id('add').click();
 await p.waitForFunction(()=>document.getElementById('prefab-plan-rows').children.length===1);
 const dl=p.waitForEvent('download');await id('save').click();
 await (await dl).saveAs(path.join(temp,'links.json'));
 const cmd=(argv,ok=true)=>{
  const r=spawnSync(path.join(ROOT,'mossrail'),['--workspace',temp,'--engine',path.resolve(process.argv[2]||'build/engine'),'prefab',...argv],{encoding:'utf8'});
  assert.equal(r.status===0,ok,r.stderr);return ok?JSON.parse(r.stdout):r.stderr;
 };
 const doc=cmd(['materialize','links.json']);
 assert(doc.nodes.some(n=>n.parent==='Pai'));
 assert(doc.nodes.some(n=>(n.id.includes('Caixa')&&n.collider2d)));
 await fs.appendFile(source,' ');
 assert.match(cmd(['materialize','links.json'],false),/MR_PREFAB_DRIFT/);
 assert.deepEqual(errors,[]);
 console.log(JSON.stringify({editor_sha256_plan:true,offline_file_inputs:true,materialized_in_cli:true,changed_bytes_rejected:true}));
 }finally{await browser.close();await fs.rm(temp,{recursive:true,force:true})}
})().catch(e=>{console.error(e);process.exitCode=1});
