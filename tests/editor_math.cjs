'use strict';
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const vm=require('node:vm'),assert=require('node:assert/strict');
const cp=require('node:child_process');
const html=fs.readFileSync(path.join(__dirname,'../tools/scene-editor.html'),'utf8');
const js=html.match(/<script>([\s\S]*?)<\/script>/)[1];
new vm.Script(js);  // parse the full actual program, not a copy.
const math=js.slice(js.indexOf('const defaults'),js.indexOf('function snapshot'));
const inverse=js.slice(js.indexOf('function inverseDelta'),js.indexOf("c.addEventListener('pointerdown'"));
const sandbox={TextEncoder,limit:1e9};
vm.runInNewContext(math+'\n'+inverse+'\nglobalThis.editorMath={validate,inverseDelta}',sandbox);
const {validate,inverseDelta}=sandbox.editorMath;
let seed=234567; const rand=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
const engine=path.resolve(process.argv[2] || 'build/engine');
const temp=fs.mkdtempSync(path.join(os.tmpdir(),'oficina-editor-math-'));
try{
 const file=path.join(temp,'scene.json');
 for(let i=0;i<40;i++){
  const nodes=Array.from({length:24},(_,n)=>({id:'n'+n,parent:n===0||rand()>.8?null:'n'+Math.floor(rand()*n),local:{position:[100*rand()-50,100*rand()-50],rotation_degrees:720*rand()-360,scale:[2*rand()-1,2*rand()-1]}})).reverse();
  for(const n of nodes.filter((_,i)=>i%7===0)) n.collider2d={box:[-1,-2,5000,4000],layer:2,mask:3};
  const input={version:1,nodes};
  fs.writeFileSync(file,JSON.stringify(input));
  const native=JSON.parse(cp.execFileSync(engine,['scene-graph','resolve',file],{encoding:'utf8'}));
  const [normalized,{world,physics}]=validate(input);
  assert.equal(native.nodes.length,normalized.nodes.length);
  for(const {id,world:w,collider2d_world:c} of native.nodes){
   for(const [index,v] of w.entries()) assert(Math.abs(v-world.get(id)[index])<1e-8,id);
   if(!c){assert(!physics.has(id));continue;}
   const local=normalized.nodes.find(n=>n.id===id).collider2d;
   assert.equal(JSON.stringify(local),JSON.stringify(nodes.find(n=>n.id===id).collider2d));
   const browser=physics.get(id);
   assert.equal(browser.layer,c.layer);assert.equal(browser.mask,c.mask);
   for(const [i,v] of c.box.entries()) assert(Math.abs(v-browser.box[i])<1e-8,id);
  }
 }
 const out=inverseDelta([0,2,-3,0,0,0],25,0);
 assert(Math.abs(out[0])<1e-9); assert(Math.abs(out[1]+25/3)<1e-9);
 assert.equal(inverseDelta([0,0,0,0,0,0],25,0),null);
 assert.throws(()=>validate({version:1,nodes:[{id:'a',parent:'b'},{id:'b',parent:'a'}]}),/ciclo/);
 console.log('Editor: syntax, 960 transform comparisons with engine, 160 collider bounds, inverse drag and cycle validation');
}finally{fs.rmSync(temp,{recursive:true,force:true});}
