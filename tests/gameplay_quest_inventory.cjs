'use strict';
const assert=require('node:assert/strict');
const {createGameplay}=require('../tools/gameplay-quest-inventory');
const spec={
 version:1,id:'forest.trial',revision:1,
 inventory:{version:1,id:'forest',slots:2,maxWeight:50,equipment:[],
   items:[{id:'wood',kind:'material',maxStack:8,weight:1},{id:'plank',kind:'material',maxStack:8,weight:1},
          {id:'medal',kind:'material',maxStack:1,weight:1}],
   recipes:[{id:'plank',inputs:[{item:'wood',count:2}],outputs:[{item:'plank',count:1}],cost:1}]},
 quests:{version:1,id:'camp',revision:1,variables:[],dialogues:[],quests:[
   {id:'bench',title:'quest.bench',kind:'main',start:'craft',stages:[
    {id:'craft',title:'stage.craft',objectives:[{id:'shape',text:'objective.shape',event:'inventory.crafted',target:'plank'}],next:[{to:null}]}]},
   {id:'award',title:'quest.award',kind:'side',start:'wait',stages:[
    {id:'wait',title:'stage.wait',objectives:[{id:'touch',text:'objective.touch',event:'inventory.added',target:'medal'}],next:[{to:null}]}]}
 ]},
 rewards:{bench:[{op:'add',item:'medal',count:1},{op:'coins',delta:5}]}
};
const game=createGameplay(spec);
const op=(s,operations)=>game.apply(s,{expected_revision:s.revision,kind:'inventory',operations});
const quest=(s,action)=>game.apply(s,{expected_revision:s.revision,kind:'quest',action});
const scenario=(game)=>{
 let s=game.initial(3);
 s=quest(s,{type:'start',quest:'bench'}).state;
 s=quest(s,{type:'start',quest:'award'}).state;
 assert.throws(()=>quest(s,{type:'event',name:'inventory.crafted',target:'plank'}),{code:'GP_RESERVED_EVENT'});
 s=op(s,[{op:'add',item:'wood',count:3}]).state;
 const before=JSON.stringify(s);
 // Wood + crafted plank fill both slots. Grant has nowhere to go. No
 // quest completion, coin charge, or item movement may escape the batch.
 assert.throws(()=>op(s,[{op:'craft',recipe:'plank'}]),{code:'INV_CAPACITY'});
 assert.equal(JSON.stringify(s),before);
 assert.equal(game.inspect(s).quests.journal.find(x=>x.id==='bench').status,'active');
 s=op(s,[{op:'remove',item:'wood',count:1}]).state;
 const won=op(s,[{op:'craft',recipe:'plank'}]);
 assert.equal(won.state.inventory.coins,7);
 assert.equal(game.inspect(won.state).quests.journal.find(x=>x.id==='bench').status,'complete');
 assert.equal(game.inspect(won.state).quests.journal.find(x=>x.id==='award').status,'active');
 assert(won.events.some(x=>x.type==='item_added'&&x.source==='reward'&&x.item==='medal'));
 assert.throws(()=>game.apply(won.state,{expected_revision:s.revision,kind:'quest',action:{type:'start',quest:'bench'}}),
   {code:'GP_CONFLICT'});
 assert.deepEqual(game.restore(JSON.parse(JSON.stringify(won.state))),won.state);
 return won;
};
assert.deepEqual(scenario(game),scenario(game));
const changed=createGameplay({...spec,revision:2});
assert.throws(()=>changed.restore(game.initial()),{code:'GP_PROFILE'});
console.log('Gameplay composition: crafting advances quest, inventory reward commits atomically, full inventory rolls back, deterministic reload');

if(process.argv.includes('--browser')){
 const path=require('node:path');
 const {chromium}=require('playwright');
 (async()=>{
  const browser=await chromium.launch({executablePath:process.env.OFICINA_CHROMIUM||undefined,args:['--no-sandbox']});
  try{
   const page=await browser.newPage({offline:true});
   const errors=[];page.on('pageerror',e=>errors.push(String(e)));
   for(const file of ['game-inventory-runtime.js','quest-web-runtime.js','gameplay-quest-inventory.js'])
    await page.addScriptTag({path:path.resolve(__dirname,'../tools',file)});
   const played=await page.evaluate(doc=>{
    const game=MossrailGameplay.createGameplay(doc);
    let s=game.initial(3);
    function q(action){s=game.apply(s,{expected_revision:s.revision,kind:'quest',action}).state;}
    function inv(operations){
     const r=game.apply(s,{expected_revision:s.revision,kind:'inventory',operations});s=r.state;return r;
    }
    q({type:'start',quest:'bench'});q({type:'start',quest:'award'});
    inv([{op:'add',item:'wood',count:3}]);
    let rejected=null;
    try{inv([{op:'craft',recipe:'plank'}]);}catch(e){rejected=e.code;}
    inv([{op:'remove',item:'wood',count:1}]);
    return {result:inv([{op:'craft',recipe:'plank'}]),rejected};
   },spec);
   assert.equal(played.rejected,'INV_CAPACITY');
   assert.deepEqual(played.result,scenario(game));
   assert.deepEqual(errors,[]);
   console.log('Gameplay composition: same events and state in offline Chromium and Node');
  }finally{await browser.close();}
 })().catch(e=>{console.error(e);process.exitCode=1});
}
