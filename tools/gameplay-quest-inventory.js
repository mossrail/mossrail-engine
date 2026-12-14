/* Offline host adapter. Both state machines commit together or not at all. */
(function(root){
'use strict';
const isNode=typeof module==='object'&&module.exports;
const inventoryAPI=isNode?require('./game-inventory-runtime.js'):root.MossrailInventory;
const questAPI=isNode?require('./quest-web-runtime.js'):root.MossrailQuests;
const own=(a,k)=>Object.prototype.hasOwnProperty.call(a,k);
class GameplayError extends Error {
 constructor(code,message){super(message);this.name='GameplayError';this.code=code}
}
const fail=(code,message)=>{throw new GameplayError(code,message)};
function exact(o,allowed,required=allowed){
 if(!o||typeof o!=='object'||Array.isArray(o)||Object.keys(o).some(k=>!allowed.includes(k))||required.some(k=>!own(o,k)))
  fail('GP_SCHEMA','Unexpected gameplay input fields.');
 return o;
}
function integer(n,lo,hi){
 if(!Number.isSafeInteger(n)||n<lo||n>hi)fail('GP_SCHEMA','Expected an integer in the gameplay range.');
 return n;
}
function board(spec){
 exact(spec,['version','id','revision','inventory','quests','rewards'],['version','id','revision','inventory','quests']);
 if(spec.version!==1||typeof spec.id!=='string'||!/^[A-Za-z][\w.-]{0,63}$/.test(spec.id))
  fail('GP_SCHEMA','Expected a version 1 gameplay profile.');
 const id=spec.id, authored=integer(spec.revision,1,1_000_000);
 const inv=inventoryAPI.create(spec.inventory),quests=questAPI.compileQuestGraph(spec.quests);
 const knownQuest=new Set(spec.quests.quests.map(q=>q.id)),items=new Set(spec.inventory.items.map(x=>x.id));
 const rewards=new Map();
 if(own(spec,'rewards')){
  if(!spec.rewards||typeof spec.rewards!=='object'||Array.isArray(spec.rewards))fail('GP_SCHEMA','Expected rewards keyed by quest.');
  for(const [quest,ops] of Object.entries(spec.rewards)){
   if(!knownQuest.has(quest)||!Array.isArray(ops)||!ops.length||ops.length>8)
    fail('GP_SCHEMA','Expected one to eight grants for a declared quest.');
   rewards.set(quest,ops.map(op=>{
    if(op?.op==='add'){
     exact(op,['op','item','count']);
     if(typeof op.item!=='string'||!items.has(op.item))fail('GP_SCHEMA','Unknown grant item.');
     return {op:'add',item:op.item,count:integer(op.count,1,256*999)};
    }
    if(op?.op==='coins'){exact(op,['op','delta']);return {op:'coins',delta:integer(op.delta,1,1_000_000)}}
    fail('GP_SCHEMA','Quest grants must add items or coins.');
   }));
  }
 }
 function initial(coins){
  return {version:1,id,authored_revision:authored,revision:0,inventory:inv.initial(coins),quests:quests.initial()};
 }
 function restore(raw){
  exact(raw,['version','id','authored_revision','revision','inventory','quests']);
  if(raw.version!==1||raw.id!==id||raw.authored_revision!==authored)
   fail('GP_PROFILE','Snapshot uses a different authored gameplay profile.');
  return {version:1,id,authored_revision:authored,revision:integer(raw.revision,0,Number.MAX_SAFE_INTEGER),
          inventory:inv.validate(raw.inventory),quests:quests.restore(raw.quests)};
 }
 function inspect(raw){
  const s=restore(raw);return {revision:s.revision,inventory:inv.inspect(s.inventory),quests:quests.inspect(s.quests)};
 }
 const mapping={item_added:'inventory.added',item_removed:'inventory.removed',crafted:'inventory.crafted',
                equipped:'inventory.equipped',consumed:'inventory.consumed'};
 function apply(raw,request){
  exact(request,['expected_revision','kind','operations','action'],['expected_revision','kind']);
  const s=restore(raw);
  if(request.expected_revision!==s.revision)fail('GP_CONFLICT','Gameplay revision changed.');
  if(s.revision===Number.MAX_SAFE_INTEGER)fail('GP_LIMIT','Gameplay revision limit reached.');
  const events=[],completed=[];
  function progress(action){
   const out=quests.reduce(s.quests,action);s.quests=out.state;
   for(const event of out.events){
    events.push({source:'quests',...event});
    if(event.type==='quest_completed')completed.push(event.quest);
   }
   if(events.length>4096)fail('GP_LIMIT','Gameplay event budget exceeded.');
  }
  if(request.kind==='inventory'){
   if(own(request,'action')||!Array.isArray(request.operations)||request.operations.length<1||request.operations.length>32)
    fail('GP_SCHEMA','Expected one to 32 inventory operations.');
   const tx=inv.apply(s.inventory,{expectedRevision:s.inventory.revision,operations:request.operations});
   s.inventory=tx.state;
   for(const event of tx.events){
    events.push({source:'inventory',...event});
    if(own(mapping,event.type)){
     const q={type:'event',name:mapping[event.type],target:event.type==='crafted'?event.recipe:event.item};
     if(event.count!==undefined)q.amount=event.count;
     progress(q);
    }
   }
  }else if(request.kind==='quest'){
   if(own(request,'operations')||!own(request,'action'))fail('GP_SCHEMA','Expected a quest action.');
   if(request.action?.type==='event'&&typeof request.action.name==='string'&&request.action.name.startsWith('inventory.'))
    fail('GP_RESERVED_EVENT','Inventory events are emitted only by successful inventory operations.');
   progress(request.action);
  }else fail('GP_SCHEMA','Unknown gameplay transaction kind.');

  for(const quest of completed) if(rewards.has(quest)){
   const reward=inv.apply(s.inventory,{expectedRevision:s.inventory.revision,operations:rewards.get(quest)});
   s.inventory=reward.state;
   for(const event of reward.events)events.push({source:'reward',quest,...event});
   if(events.length>4096)fail('GP_LIMIT','Gameplay event budget exceeded.');
  }
  // No caller state was mutated; any error before this point yields no commit.
  s.revision++;
  return {state:s,events};
 }
 return Object.freeze({initial,restore,inspect,apply});
}
const api=Object.freeze({createGameplay:board,GameplayError});
if(isNode)module.exports=api;else root.MossrailGameplay=api;
})(globalThis);
