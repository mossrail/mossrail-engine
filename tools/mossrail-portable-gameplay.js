/* Declarative bridge from real portable WebAssembly frames to atomic game systems. */
(function(root){
'use strict';
const node=typeof module==='object'&&module.exports;
const api=node?require('./gameplay-quest-inventory.js'):root.MossrailGameplay;
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
const id=x=>typeof x==='string'&&/^[A-Za-z][\w.-]{0,63}$/.test(x);
const selector=x=>typeof x==='string'&&x.length>=1&&x.length<=64&&!/[\x00-\x1f\x7f\uD800-\uDFFF]/u.test(x);
const integer=(x,min,max)=>Number.isSafeInteger(x)&&x>=min&&x<=max;
const clone=x=>JSON.parse(JSON.stringify(x));
function fault(code,message){return Object.assign(new Error(message),{code});}
function guard(ok,message){if(!ok)throw fault('PG_PROFILE',message);}
function object(o,required,optional=[]){
 guard(o&&typeof o==='object'&&!Array.isArray(o)&&required.every(k=>own(o,k))&&
       Object.keys(o).every(k=>required.includes(k)||optional.includes(k)),'Unexpected or missing bridge fields.');
}
function connect(profile){
 object(profile,['version','gameplay','start_quests','rules'],['initial_coins']);
 guard(profile.version===1,'Unsupported portable gameplay profile.');
 const board=api.createGameplay(profile.gameplay);
 const quests=new Set(profile.gameplay.quests.quests.map(q=>q.id));
 const items=new Set(profile.gameplay.inventory.items.map(i=>i.id));
 const start=Array.isArray(profile.start_quests)?[...profile.start_quests]:profile.start_quests;
 guard(Array.isArray(start)&&start.length<=16&&start.every(q=>quests.has(q))&&new Set(start).size===start.length,
       'Expected up to 16 distinct, known startup quests.');
 const coins=own(profile,'initial_coins')?profile.initial_coins:0;
 guard(integer(coins,0,1_000_000),'Invalid initial coin count.');
 guard(Array.isArray(profile.rules)&&profile.rules.length>=1&&profile.rules.length<=32,'Expected 1..32 event rules.');
 const ruleIds=new Set();
 const rules=profile.rules.map(rule=>{
  object(rule,['id','match','action'],['once']);
  guard(id(rule.id)&&!ruleIds.has(rule.id),'Invalid or duplicate event rule ID.');
  ruleIds.add(rule.id);
  guard(!own(rule,'once')||typeof rule.once==='boolean','once must be a Boolean.');
  object(rule.match,['type'],['actor','item']);
  guard(id(rule.match.type)&&['actor','item'].every(k=>!own(rule.match,k)||selector(rule.match[k])),'Invalid engine event selector.');
  const a=rule.action;
  if(a?.kind==='inventory'){
   object(a,['kind','grant']);
   guard(Array.isArray(a.grant)&&a.grant.length>=1&&a.grant.length<=8,'Expected 1..8 grants.');
   for(const grant of a.grant){
    object(grant,['item','count']);
    guard(items.has(grant.item)&&integer(grant.count,1,999),'Invalid grant item or count.');
   }
   return {id:rule.id,once:rule.once!==false, match:{...rule.match}, request:{
    kind:'inventory',operations:a.grant.map(g=>({op:'add',...g}))}};
  }
  object(a,['kind','event'],['target']);
  guard(a.kind==='quest'&&id(a.event)&&!a.event.startsWith('inventory.')&&
        (!own(a,'target')||id(a.target)),'Invalid external quest event.');
  return {id:rule.id,once:rule.once!==false,match:{...rule.match},
   request:{kind:'quest',action:{type:'event',name:a.event,...(own(a,'target')?{target:a.target}:{})}}};
 });

 let state, frame, done, error, receipts;
 function reset(){
  let next=board.initial(coins);
  for(const quest of start)
   next=board.apply(next,{expected_revision:next.revision,kind:'quest',action:{type:'start',quest}}).state;
  state=next; frame=-1; done=new Set(); error=null; receipts=[];
 }
 reset();

 function observeFrame(report){
  // The host keeps stepping even if the extension rejects a frame; stop this
  // bridge instead of trying to fabricate future progress from a partial history.
  if(error)return false;
  try{
   if(!report||!integer(report.frame,0,Number.MAX_SAFE_INTEGER)||
      !Array.isArray(report.events)||report.events.length>256)
    throw fault('PG_FRAME','Invalid portable engine frame.');
   if(report.frame===frame)return true; // last frame seen twice is idempotent
   if(report.frame!==frame+1)throw fault('PG_FRAME_GAP','Every completed frame must be delivered in order.');
   let pending=state, nextDone=new Set(done);
   const newly=[];
   for(const event of report.events){
    if(!event||typeof event.type!=='string')throw fault('PG_FRAME','Malformed portable engine event.');
    for(const rule of rules){
     if((rule.once&&nextDone.has(rule.id))||!Object.entries(rule.match).every(([k,v])=>own(event,k)&&event[k]===v))
      continue;
     if(newly.length===32)throw fault('PG_EVENT_BUDGET','At most 32 matched rules per frame.');
     const result=board.apply(pending,{...rule.request,expected_revision:pending.revision});
     pending=result.state;
     newly.push({frame:report.frame,rule:rule.id,engine_type:event.type,
                  engine_actor:event.actor??null,engine_item:event.item??null,
                  effects:result.events.map(e=>e.type),revision:pending.revision});
     if(rule.once)nextDone.add(rule.id);
    }
   }
   state=pending; done=nextDone; frame=report.frame;
   receipts=receipts.concat(newly).slice(-64);
   return true;
  }catch(e){
   error={code:e.code??'PG_INTERNAL',frame:typeof report?.frame==='number'?report.frame:null,message:String(e.message).slice(0,250)};
   return false;
  }
 }
 function inspect(){
  return {frame,fault:error?{...error}:null,applied:[...done],game:board.inspect(state),receipts:clone(receipts)};
 }
 return Object.freeze({observeFrame,reset,inspect});
}
const exports=Object.freeze({connect});
if(node)module.exports=exports;else root.MossrailPortableGameplay=exports;
})(globalThis);
