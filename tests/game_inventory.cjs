'use strict';
const assert=require('node:assert/strict');
const cp=require('node:child_process');
const path=require('node:path');
const vm=require('node:vm');
const fs=require('node:fs');
const apiPath=path.join(__dirname,'../tools/game-inventory-runtime.js');
const cli=path.join(__dirname,'../tools/game-inventory-cli.cjs');
const {create}=require(apiPath);
const catalog={version:1,id:'fixture.v1',slots:4,maxWeight:120,equipment:['main','body'],items:[
  {id:'wood',kind:'material',maxStack:5,weight:2},
  {id:'ore',kind:'material',maxStack:8,weight:3},
  {id:'blade',kind:'equipment',slot:'main',maxStack:1,weight:12,maxDurability:3,modifiers:{atk:7},rarity:'rare'},
  {id:'stick',kind:'equipment',slot:'main',maxStack:1,weight:1,modifiers:{atk:1,reach:2}},
  {id:'armor',kind:'equipment',slot:'body',maxStack:1,weight:9,modifiers:{armor:9}},
  {id:'tea',kind:'consumable',maxStack:3,weight:1,consume:{heal:4}},
  {id:'heavy',kind:'material',maxStack:5,weight:120}
],recipes:[
  {id:'forge',inputs:[{item:'wood',count:3},{item:'ore',count:2}],outputs:[{item:'blade',count:1}],cost:4},
  {id:'expensive',inputs:[{item:'wood',count:1}],outputs:[{item:'tea',count:1}],cost:200},
  {id:'space',inputs:[{item:'wood',count:1}],outputs:[{item:'tea',count:9}],cost:1}
]};
const a=create(catalog);
const run=(s,...operations)=>a.apply(s,{expectedRevision:s.revision,operations});
const bad=(code,i,fn)=>assert.throws(fn,e=>e.code===code&&e.opIndex===i);
const add=(item,count)=>({op:'add',item,count});
const empty=a.initial(10);
const {state:s}=run(empty,add('wood',7),add('ore',2));
assert.deepEqual(s.slots.map(v=>v?.count??0),[5,2,2,0]);
assert.deepEqual(empty.slots,[null,null,null,null]);
assert.equal(s.revision,1);
assert.equal(a.inspect(s).weight,20);
bad('INV_CONFLICT',null,()=>a.apply(s,{expectedRevision:0,operations:[add('wood',1)]}));
bad('INV_WEIGHT',1,()=>run(s,{op:'coins',delta:5},add('heavy',1)));
bad('INV_QUANTITY',0,()=>run(s,{op:'remove',item:'wood',count:50}));
bad('INV_COINS',0,()=>run(s,{op:'craft',recipe:'expensive'}));
bad('INV_CAPACITY',0,()=>run(s,{op:'craft',recipe:'space'}));
assert.equal(s.coins,10);
assert.deepEqual(s.slots.map(v=>v?.count??0),[5,2,2,0]);
const crafted=run(s,{op:'craft',recipe:'forge'});
assert.deepEqual(crafted.state.slots,[{item:'wood',count:2},{item:'wood',count:2},{item:'blade',count:1,durability:3},null]);
assert.deepEqual(crafted.events,[{type:'crafted',recipe:'forge',outputs:[{item:'blade',count:1}]}]);
assert.equal(crafted.state.coins,6);
const equipped=run(crafted.state,{op:'equip',from:2,slot:'main'}).state;
assert.deepEqual(a.inspect(equipped).modifiers,{atk:7});
const compare=a.compareEquipment(run(equipped,add('stick',1)).state,'stick');
assert.equal(compare.available,true);
assert.equal(compare.current.item,'blade');
assert.equal(compare.weightDelta,-11);
assert.deepEqual(compare.modifierDelta,{atk:-6,reach:2});
assert.equal(a.compareEquipment(equipped,'stick').available,false);
assert.equal(a.inspect(equipped).weight,20);
assert.equal(a.inspect(equipped,{kind:'equipment'}).rows.length,0);
const mixed=run(equipped,add('tea',3),add('armor',1)).state;
bad('INV_CAPACITY',0,()=>run(mixed,{op:'unequip',slot:'main'}));
const spent=run(mixed,{op:'consume',from:2},{op:'equip',from:3,slot:'body'},{op:'unequip',slot:'main'});
assert.deepEqual(spent.events[0].effects,{heal:4});
assert.deepEqual(a.inspect(spent.state).modifiers,{armor:9});
assert.equal(a.inspect(spent.state,{rarity:'rare'}).rows[0].slot,3);
const again=run(spent.state,{op:'equip',from:3,slot:'main'},{op:'wear',slot:'main',amount:1});
assert.equal(again.state.equipment.main.durability,2);
const broken=run(again.state,{op:'wear',slot:'main',amount:2});
assert.equal(broken.events[0].type,'broken');
assert.equal(broken.state.equipment.main,null);
assert.deepEqual(a.inspect(broken.state).modifiers,{armor:9});
const moved=run(s,{op:'move',from:0,to:1,count:2},{op:'move',from:2,to:1,count:2}).state;
assert.deepEqual(moved.slots,[{item:'wood',count:3},{item:'ore',count:2},{item:'wood',count:4},null]);
assert.deepEqual(a.inspect(moved,{sort:'item'}).rows.map(v=>v.item),['ore','wood','wood']);
assert.deepEqual(a.inspect(moved,{sort:'weight'}).rows.map(v=>v.slot),[2,0,1]);
bad('INV_VERSION',null,()=>a.validate({...s,version:2}));
bad('INV_SCHEMA',null,()=>a.validate({...s,slots:[{item:'wood',count:6},null,null,null]}));
bad('INV_SCHEMA',null,()=>a.validate({...s,slots:[{item:'wood',count:5,durability:1},null,null,null]}));
bad('INV_SCHEMA',null,()=>a.validate({...s,equipment:{...s.equipment,head:null}}));
bad('INV_SLOT',null,()=>a.validate({...s,equipment:{...s.equipment,main:{item:'armor',count:1}}}));
assert.deepEqual(a.validate(JSON.parse(JSON.stringify(spent.state))),spent.state);
// Model-check one longer trace for conservation and exact replay after JSON round-trip.
let seed=3331;
const rnd=n=>{seed=(Math.imul(1664525,seed)+1013904223)>>>0;return (seed>>>16)%n;};
let sim=run(a.initial(),add('wood',8),add('ore',5),add('blade',1)).state;
let success=0;
for(let i=0;i<240;i++){
  const from=rnd(4),to=(from+1+rnd(3))%4;
  const ops=[
    {op:'move',from,to,count:1+rnd(4)},{op:'equip',from,slot:'main'},
    {op:'unequip',slot:'main'}
  ];
  try{
    const chosen=ops[rnd(ops.length)];
    const next=run(sim,chosen);
    assert.deepEqual(next,run(a.validate(JSON.parse(JSON.stringify(sim))),chosen));
    sim=next.state;success++;
  }catch(error){ if(!['INV_CAPACITY','INV_SLOT'].includes(error.code)) throw error; }
  const stacks=[...sim.slots,...Object.values(sim.equipment)].filter(Boolean);
  assert.deepEqual(Object.fromEntries(['wood','ore','blade'].map(k=>[k,stacks.filter(v=>v.item===k).reduce((n,v)=>n+v.count,0)])),
    {wood:8,ore:5,blade:1});
  assert.equal(a.inspect(sim).weight,43);
}
assert(success>10,success);
const request={action:'apply',catalog,state:s,batch:{expectedRevision:s.revision,operations:[{op:'craft',recipe:'forge'}]}};
function shell(input){return cp.spawnSync(process.execPath,[cli],{input,encoding:'utf8'});}
let p=shell(JSON.stringify(request));
assert.equal(p.status,0,p.stderr);
assert.deepEqual(JSON.parse(p.stdout).result,crafted);
p=shell(JSON.stringify({...request,batch:{...request.batch,expectedRevision:0}}));
assert.equal(p.status,3);assert.equal(JSON.parse(p.stderr).diagnostic.code,'INV_CONFLICT');
p=shell(Buffer.from([0xff]));assert.equal(p.status,2);assert.equal(JSON.parse(p.stderr).diagnostic.code,'INV_JSON');
p=shell(' '.repeat(1_048_577));assert.equal(p.status,2);assert.equal(JSON.parse(p.stderr).diagnostic.code,'INV_LIMIT');
const isolated=vm.createContext({serialized:JSON.stringify(request)});
vm.runInContext(fs.readFileSync(apiPath,'utf8'),isolated);
const globalResult=vm.runInContext('const r=JSON.parse(serialized); JSON.stringify(MossrailInventory.create(r.catalog).apply(r.state,r.batch))',isolated);
assert.deepEqual(JSON.parse(globalResult),crafted);
if(process.argv.includes('--browser')){
  const {chromium}=require('playwright');
  const os=require('node:os');
  const {pathToFileURL}=require('node:url');
  (async()=>{
    const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'mossrail-inventory-browser-'));
    let browser;
    try{
      const html=path.join(tmp,'test.html');
      fs.writeFileSync(html,'<!doctype html><meta charset="utf-8"><title>Inventory functional test</title>');
      browser=await chromium.launch({executablePath:process.env.OFICINA_CHROMIUM||undefined,args:['--no-sandbox']});
      const page=await browser.newPage({offline:true});
      await page.goto(pathToFileURL(html).href);
      await page.addScriptTag({path:apiPath});
      const measured=await page.evaluate(r=>{
        const inventory=MossrailInventory.create(r.catalog);
        const result=inventory.apply(r.state,r.batch);
        localStorage.setItem('test-save',JSON.stringify(result.state));
        return result;
      },request);
      assert.deepEqual(measured,crafted);
      await page.reload();
      await page.addScriptTag({path:apiPath});
      const recovered=await page.evaluate(c=>{
        const inventory=MossrailInventory.create(c);
        const state=inventory.validate(JSON.parse(localStorage.getItem('test-save')));
        return inventory.apply(state,{expectedRevision:state.revision,operations:[{op:'equip',from:2,slot:'main'}]});
      },catalog);
      assert.deepEqual(recovered.state,equipped);
      console.log('Inventory Chromium offline: crafted result matches Node; persisted and reloaded save; equipped from restored state.');
    }finally{if(browser)await browser.close();fs.rmSync(tmp,{recursive:true,force:true});}
  })().catch(error=>{console.error(error);process.exitCode=1;});
}
console.log('Inventory: stacks, weight, move/split, swapping, crafting, effects, durability, atomic batches, save roundtrip, CLI and browser-global parity.');
