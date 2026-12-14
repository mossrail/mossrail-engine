'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {spawnSync}=require('node:child_process');
const {chromium}=require('playwright');
const {edit}=require('../tools/editor-scene-arrange.js');
const root=path.resolve(__dirname,'..');
const entry=process.argv[2]?path.resolve(process.argv[2]):path.join(root,'tools/scene-editor.html');
const p=(x,y,rotation_degrees=0,scale=[1,1])=>({position:[x,y],rotation_degrees,scale});
const scene={version:1,nodes:[
 {id:'Pai',parent:null,local:p(10,20,90,[2,.5])},
 {id:'A',parent:'Pai',local:p(0,0),collider2d:{box:[0,0,2,3]}},
 {id:'B',parent:'Pai',local:p(2,4)},
 {id:'C',parent:'Pai',local:p(10,8)},
 {id:'Filho',parent:'A',local:p(3,3)},
],visual:{sprites:{},motion:{duration:2,tracks:{A:[{t:0,local:p(1,2)}]}}}};
const mat=(a=1,b=0,c=0,d=1,x=0,y=0)=>[a,b,c,d,x,y];
const snapshot={doc:scene,selected:['A','B','C'],primary:'C',world:new Map([
 ['Pai',mat(0,2,-.5,0,10,20)],['A',mat(0,2,-.5,0,10,20)],['B',mat(0,2,-.5,0,8,24)],['C',mat(0,2,-.5,0,6,40)],
])};
const find=(doc,id)=>doc.nodes.find(n=>n.id===id);
const near=(actual,expected)=>{assert.ok(actual.every((n,i)=>Math.abs(n-expected[i])<1e-8),[actual,expected]);};
const result=edit(snapshot,'align-x');
near(find(result.doc,'A').local.position,[0,8]);
near(result.doc.visual.motion.tracks.A[0].local.position,[1,10]);
const spread=edit(snapshot,'spread-y');
near(find(spread.doc,'B').local.position,[5,4]);
assert.throws(()=>edit({...snapshot,locked:id=>id==='B'},'group'),/bloqueados/);
assert.throws(()=>edit({...snapshot,selected:['Pai','A']},'group'),/independentes/);
const group=edit(snapshot,'group'),unpacked=edit({doc:group.doc,selected:group.selected},'ungroup');
assert.deepEqual(unpacked.doc,scene);
const dup=edit({...snapshot,selected:['A','Filho']},'duplicate');
assert.equal(find(dup.doc,'Filho cópia').parent,'A cópia');
assert.deepEqual(find(dup.doc,'A cópia').collider2d,find(scene,'A').collider2d);
assert.deepEqual(dup.doc.visual.motion.tracks['A cópia'],scene.visual.motion.tracks.A);
const long='á'.repeat(64);
const renamed=edit({doc:{nodes:[{id:long,parent:null,local:p(0,0)}]},selected:[long]},'duplicate');
assert.ok(Buffer.byteLength(renamed.selected[0])<=128);
assert.ok(renamed.selected[0].endsWith(' cópia'));

const temp=fs.mkdtempSync(path.join(os.tmpdir(),'editor-scene-arrange-'));
const source=fs.readFileSync(entry,'utf8');
let run=entry;
if(!source.includes('/* Serializable scene arrangement operations')){
 const css=fs.readFileSync(path.join(root,'tools/editor-scene-arrange.css'),'utf8');
 const code=fs.readFileSync(path.join(root,'tools/editor-scene-arrange.js'),'utf8');
 const marker="else status('Pronto · Selecione um nó ou explore os assets do projeto.');";
 assert.equal(source.split(marker).length,2);
 const install="MossrailEditorSceneArrange.install({snapshot:()=>({doc:copy(doc),selected:[...chosen],primary:sel,world:results.world}),apply:(edit,label)=>commit(()=>{doc=edit.doc;setSelection(edit.selected,edit.primary)},label),status});";
 run=path.join(temp,'editor.html');
 fs.writeFileSync(run,source.replace('</head>','<style>'+css+'</style><script>'+code+'</script></head>')
                            .replace(marker,marker+'\n'+install));
}
(async()=>{
 const b=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM||undefined,args:['--no-sandbox']});
 try{
  const q=await b.newPage({viewport:{width:1280,height:850},offline:true,acceptDownloads:true});
  q.setDefaultTimeout(8000);
  await q.goto(pathToFileURL(run).href);
  const file=(data,name='test.json')=>({name,mimeType:'application/json',buffer:Buffer.from(JSON.stringify(data))});
  await q.locator('#file').setInputFiles(file(scene));
  await q.locator('#tree [data-node="A"]').waitFor();
  const choose=async names=>{
   for(let i=0;i<names.length;i++)await q.locator('#tree [data-node="'+names[i]+'"]').click({modifiers:i?['Control']:[]});
  };
  const panel=q.locator('#ms-arrange-dialog'), action=op=>q.locator('#ms-arrange-'+op).click();
  const open=async()=>{
   await q.locator('.file-menu summary').filter({hasText:/^Editar$/}).click();
   await q.locator('#ms-arrange-open').click();
   await panel.waitFor();
  };
  async function read(){
   const saved=q.waitForEvent('download');await q.locator('#export').click();
   return JSON.parse(fs.readFileSync(await (await saved).path(),'utf8'));
  }
  await choose(['A','B','C']);await open();
  assert.match(await q.locator('#ms-arrange-selection').textContent(),/^3 nós/);
  await action('spread-y');await action('align-x');await action('close');
  let data=await read();
  near(find(data,'B').local.position,[5,8]);
  near(find(data,'A').local.position,[0,8]);
  near(data.visual.motion.tracks.A[0].local.position,[1,10]);
  await open();await action('group');await action('close');
  data=await read();
  assert.equal(find(data,'A').parent,'Grupo 1');
  assert.equal(find(data,'Grupo 1').parent,'Pai');
  await open();await action('duplicate');await action('close');
  data=await read();
  assert.equal(find(data,'A cópia').parent,'Grupo 1 cópia');
  assert.equal(find(data,'Filho cópia').parent,'A cópia');
  assert.deepEqual(find(data,'A cópia').collider2d,{box:[0,0,2,3]});
  assert.deepEqual(data.visual.motion.tracks['A cópia'],data.visual.motion.tracks.A);
  await q.locator('#undo').click();
  assert.equal(find(await read(),'Grupo 1 cópia'),undefined);
  await q.locator('#redo').click();
  assert.ok(find(await read(),'Grupo 1 cópia'));
  await choose(['Grupo 1']);
  await open();await action('ungroup');await action('close');
  assert.equal(find(await read(),'A').parent,'Pai');
  await choose(['C']);await open();
  const chooseFile=q.waitForEvent('filechooser');await action('instantiate');
  await (await chooseFile).setFiles(file({version:1,nodes:[{id:'Prefab',parent:null,local:p(6,7)}]},'prefab.json'));
  await q.locator('#tree [data-node="Prefab"]').waitFor();
  assert.equal(await q.locator('#id').inputValue(),'Prefab');
  data=await read();assert.equal(find(data,'Prefab').parent,'C');
  const engine=process.argv[3]?path.resolve(process.argv[3]):path.join(root,'build/engine');
  if(fs.existsSync(engine)){
   const exported=path.join(temp,'exported.json');fs.writeFileSync(exported,JSON.stringify(data));
   const native=spawnSync(engine,['scene-graph','resolve',exported],{encoding:'utf8'});
   assert.equal(native.status,0,native.stderr);
   const {nodes}=JSON.parse(native.stdout);
   assert.equal(nodes.find(n=>n.id==='Prefab').parent,'C');
   near(nodes.find(n=>n.id==='A').world.slice(4),[6,20]);
  }
  console.log('OK: arranjo puro; Chromium offline por menu, alinhamento, distribuição, grupo, duplicação, undo/redo, instância materializada por arquivo e JSON verificável.');
 }finally{await b.close();fs.rmSync(temp,{recursive:true,force:true})}
})().catch(error=>{console.error(error);process.exitCode=1});
