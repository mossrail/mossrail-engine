/* Mossrail quest assets v1: data-only deterministic reducer, usable offline. */
(function(root) {
'use strict';
class QuestError extends Error {
 constructor(code,path,message) {super(message);this.name='QuestError';this.code=code;this.path=path;}
}
const bad=(c,p,m)=>{throw new QuestError(c,p,m);};
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
const record=o=>o!==null&&typeof o==='object'&&[Object.prototype,null].includes(Object.getPrototypeOf(o));
const id=(v,p)=>{
 if(typeof v!=='string'||! /^[a-zA-Z][a-zA-Z0-9_.:-]{0,63}$/.test(v)||['__proto__','prototype','constructor'].includes(v))bad('MQ_ID',p,'Expected a safe identifier of 1–64 ASCII characters.');
 return v;
};
function object(v,p,required=[],optional=[]){
 if(!record(v)||Object.keys(v).some(k=>!required.includes(k)&&!optional.includes(k))||required.some(k=>!own(v,k)))
  bad('MQ_FIELDS',p,'Object has missing or unsupported fields.');
 return v;
}
function list(v,p,max=64,min=0){
 if(!Array.isArray(v)||v.length<min||v.length>max)bad('MQ_ARRAY',p,'Array size out of range.');
 return v;
}
function integer(v,p,min,max) {
 if(!Number.isSafeInteger(v)||v<min||v>max)bad('MQ_RANGE',p,`Expected integer in [${min}, ${max}].`);
 return v;
}
const index=(arr,p)=>{
 const m=new Map();
 arr.forEach((v,i)=>{
  if(!record(v))bad('MQ_FIELDS',`${p}[${i}]`,'Expected a record.');
  const name=id(v.id,`${p}[${i}].id`);
  if(m.has(name))bad('MQ_DUPLICATE',`${p}[${i}].id`,'Duplicate ID.');
  m.set(name,v);
 });
 return m;
};
const ref=(map,name,p)=>{
 id(name,p);
 if(!map.has(name))bad('MQ_REFERENCE',p,`Unknown reference: ${name}`);
 return map.get(name);
};
const defaultFor=type=>type==='flag'?false:0;
function value(v,type,p){
 if(type==='flag'){
  if(typeof v!=='boolean')bad('MQ_FIELDS',p,'Expected a boolean flag.');
  return v;
 }
 return integer(v,p,-1000000,1000000);
}
function acyclic(map,edges,p,start){
 const done=new Set(),visiting=new Set();
 function visit(key){
  if(visiting.has(key))bad('MQ_CYCLE',p,`Cycle at ${key}.`);
  if(done.has(key))return;
  visiting.add(key);
  for(const to of edges(map.get(key)))visit(to);
  visiting.delete(key);done.add(key);
 }
 if(start===undefined)for(const key of map.keys())visit(key);else {
  visit(start);
  if(done.size!==map.size)bad('MQ_UNREACHABLE',p,'An authored node is structurally unreachable from start.');
 }
}
function validate(source) {
 object(source,'$', ['version','id','revision','quests'],['variables','dialogues']);
 if(source.version!==1)bad('MQ_VERSION','$.version','Unsupported quest document version.');
 id(source.id,'$.id');integer(source.revision,'$.revision',1,2147483647);
 const vars=index(list(own(source,'variables')?source.variables:[],'$.variables',128),'$.variables');
 const quests=index(list(source.quests,'$.quests',128),'$.quests');
 const dialogues=index(list(own(source,'dialogues')?source.dialogues:[],'$.dialogues',128),'$.dialogues');
 for(const [k,v] of vars){
  const p=`variables.${k}`;
  object(v,p,['id','type'],['initial']);
  if(!['flag','integer','reputation','relationship'].includes(v.type))bad('MQ_FIELDS',p,'Unknown variable type.');
  if(own(v,'initial'))value(v.initial,v.type,p+'.initial');
 }
 const conditions=(arr,p)=>{
  if(arr===undefined)return;
  for(const c of list(arr,p)){
   if(record(c)&&c.op==='completed'){
    object(c,p,['op','quest']);ref(quests,c.quest,p+'.quest');
   }else{
    object(c,p,['op','var','value']);
    const v=ref(vars,c.var,p+'.var');
    if(!['eq','gte','lte'].includes(c.op)||(v.type==='flag'&&c.op!=='eq'))bad('MQ_FIELDS',p,'Unsupported condition.');
    value(c.value,v.type,p+'.value');
   }
  }
 };
 const effects=(arr,p)=>{
  if(arr===undefined)return;
  for(const e of list(arr,p)){
   object(e,p,['op','var','value']);
   const v=ref(vars,e.var,p+'.var');
   if(e.op!=='set'&&(e.op!=='add'||v.type==='flag'))bad('MQ_FIELDS',p,'Unsupported effect.');
   value(e.value,v.type,p+'.value');
  }
 };
 const route=(arr,p,targets,isChoice)=>{
  let fallback=false;
  if(isChoice)index(list(arr,p,32,1),p);
  for(const r of list(arr,p,32,1)){
   if(fallback&&!isChoice)bad('MQ_UNREACHABLE',p,'A first-match transition follows the unconditional fallback.');
   object(r,p,isChoice?['id','text','to']:['to'],['when','effects']);
   if(isChoice)id(r.text,p+'.text');
   if(r.to!==null)ref(targets,r.to,p+'.to');
   conditions(r.when,p+'.when');effects(r.effects,p+'.effects');
   if(!(r.when?.length))fallback=true;
  }
  if(!fallback)bad('MQ_UNREACHABLE',p,'An unconditional fallback is required.');
 };
 for(const [k,q] of quests){
  const p=`quests.${k}`;
  object(q,p,['id','title','kind','start','stages'],['requires','when','rewards','codex','auto_event']);
  if(!['main','side','optional'].includes(q.kind))bad('MQ_FIELDS',p+'.kind','Unknown quest kind.');
  id(q.title,p+'.title');if(own(q,'codex'))id(q.codex,p+'.codex');
  if(own(q,'auto_event'))id(q.auto_event,p+'.auto_event');
  const prereqs=list(own(q,'requires')?q.requires:[],p+'.requires');
  if(new Set(prereqs).size!==prereqs.length)bad('MQ_DUPLICATE',p+'.requires','Duplicate quest prerequisite.');
  prereqs.forEach(x=>ref(quests,x,p+'.requires'));
  conditions(q.when,p+'.when');effects(q.rewards,p+'.rewards');
  const stages=index(list(q.stages,p+'.stages',64,1),p+'.stages');
  ref(stages,q.start,p+'.start');
  for(const [node,s] of stages){
   const sp=p+'.stages.'+node;
   object(s,sp,['id','title','objectives','next']);
   id(s.title,sp+'.title');
   const objectives=index(list(s.objectives,sp+'.objectives',32),sp+'.objectives');
   for(const [name,o] of objectives){
    const op=sp+'.objectives.'+name;
    object(o,op,['id','text','event'],['target','count','when']);
    id(o.text,op+'.text');id(o.event,op+'.event');
    if(own(o,'target'))id(o.target,op+'.target');
    if(own(o,'count'))integer(o.count,op+'.count',1,1000000);
    conditions(o.when,op+'.when');
   }
   route(s.next,sp+'.next',stages,false);
  }
  acyclic(stages,s=>s.next.map(n=>n.to).filter(x=>x!==null),p+'.stages',q.start);
 }
 acyclic(quests,q=>[...(q.requires??[]),...(q.when??[]).filter(x=>x.op==='completed').map(x=>x.quest)],'$.quests');
 for(const [k,d] of dialogues){
  const p=`dialogues.${k}`;
  object(d,p,['id','start','nodes'],['when']);
  conditions(d.when,p+'.when');
  const nodes=index(list(d.nodes,p+'.nodes',64,1),p+'.nodes');
  ref(nodes,d.start,p+'.start');
  for(const [key,node] of nodes){
   const n=p+'.nodes.'+key;
   object(node,n,['id','text','choices'],['speaker','subtitle','voice']);
   for(const name of ['text','speaker','subtitle','voice'])if(own(node,name))id(node[name],n+'.'+name);
   if(node.choices?.length===0)list(node.choices,n+'.choices');else route(node.choices,n+'.choices',nodes,true);
  }
  acyclic(nodes,n=>n.choices.map(c=>c.to).filter(x=>x!==null),p+'.nodes',d.start);
 }
 return {vars,quests,dialogues};
}
function compileQuestGraph(source){
 // Defensive immutable data snapshot; later consumer mutations don't edit authoring.
 validate(source);
 let doc,bytes;
 try{bytes=JSON.stringify(source);doc=JSON.parse(bytes);}catch{bad('MQ_FIELDS','$','Graph must be JSON data.');}
 if(bytes.length>1048576)bad('MQ_LIMIT','$','Quest graph exceeds the supported JSON size.');
 const {vars,quests,dialogues}=validate(doc);
 const copy=x=>JSON.parse(JSON.stringify(x));
 const empty=()=>({version:1,graph:doc.id,revision:doc.revision,variables:Object.fromEntries([...vars].map(([k,v])=>[k,own(v,'initial')?v.initial:defaultFor(v.type)])),quests:{},dialogue:null});
 const matches=(st,arr=[])=>arr.every(c=>{
  if(c.op==='completed')return own(st.quests,c.quest)&&st.quests[c.quest].status==='complete';
  const n=st.variables[c.var];
  return c.op==='eq'?n===c.value:c.op==='gte'?n>=c.value:n<=c.value;
 });
 const questReady=(st,q)=>!own(st.quests,q.id)&&(q.requires??[]).every(id=>own(st.quests,id)&&st.quests[id].status==='complete')&&matches(st,q.when);
 const stage=(q,key)=>q.stages.find(x=>x.id===key);
 const dialogueNode=(dialogue,key)=>dialogue.nodes.find(x=>x.id===key);
 function state(raw){
  object(raw,'state',['version','graph','revision','variables','quests','dialogue']);
  if(raw.version!==1||raw.graph!==doc.id||raw.revision!==doc.revision)bad('MQ_VERSION','state','Save belongs to a different graph revision.');
  object(raw.variables,'state.variables',[...vars.keys()]);
  for(const [k,v] of vars)value(raw.variables[k],v.type,'state.variables.'+k);
  if(!record(raw.quests))bad('MQ_FIELDS','state.quests','Expected quest progress map.');
  for(const [k,q] of Object.entries(raw.quests)){
   const def=ref(quests,k,'state.quests');
   const p=`state.quests.${k}`;
   object(q,p,['status','stage','counts']);
   if(q.status==='active'){
    const s=stage(def,q.stage);
    if(!s)bad('MQ_REFERENCE',p,'Unknown active stage.');
    object(q.counts,p+'.counts',s.objectives.map(x=>x.id));
    for(const o of s.objectives)integer(q.counts[o.id],p+'.counts.'+o.id,0,o.count??1);
    if(s.objectives.every(o=>q.counts[o.id]>=(o.count??1)))bad('MQ_FIELDS',p,'Active stage is already fulfilled.');
   }else if(q.status==='complete'&&q.stage===null)object(q.counts,p+'.counts');
   else bad('MQ_FIELDS',p,'Unknown quest progress status.');
   if((def.requires??[]).some(need=>!own(raw.quests,need)||raw.quests[need]?.status!=='complete'))
    bad('MQ_FIELDS',p,'Missing prerequisite in save.');
  }
  if(raw.dialogue!==null){
   object(raw.dialogue,'state.dialogue',['id','node']);
   const d=ref(dialogues,raw.dialogue.id,'state.dialogue.id');
   if(!dialogueNode(d,raw.dialogue.node))bad('MQ_REFERENCE','state.dialogue.node','Unknown dialogue node.');
  }
  return copy(raw);
 }
 function apply(st,steps=[],notifications){
  for(const e of steps){
   const previous=st.variables[e.var];
   const updated=e.op==='set'?e.value:value(previous+e.value,vars.get(e.var).type,'effect.'+e.var);
   if(previous!==updated){
    st.variables[e.var]=updated;notifications.push({type:'variable_changed',variable:e.var,before:previous,after:updated});
   }
  }
 }
 function enter(st,q,key,notes) {
  const s=stage(q,key);
  st.quests[q.id]={status:'active',stage:key,counts:Object.fromEntries(s.objectives.map(o=>[o.id,0]))};
  notes.push({type:'stage_entered',quest:q.id,stage:key});
 }
 function settle(st,q,notes){
  // Authoring validation guarantees an acyclic graph; entering empty stages is bounded.
  while(st.quests[q.id].status==='active'){
   const current=st.quests[q.id],s=stage(q,current.stage);
   if(s.objectives.some(o=>current.counts[o.id]<(o.count??1)))break;
   const next=s.next.find(r=>matches(st,r.when));
   apply(st,next.effects,notes);
   if(next.to===null){
    st.quests[q.id]={status:'complete',stage:null,counts:{}};
    apply(st,q.rewards,notes);
    notes.push({type:'quest_completed',quest:q.id,...(q.codex?{codex:q.codex}:{})});
   }else enter(st,q,next.to,notes);
  }
 }
 function begin(st,q,notes){
  notes.push({type:'quest_started',quest:q.id});
  enter(st,q,q.start,notes);settle(st,q,notes);
 }
 function reduce(raw,action){
  const st=state(raw),notes=[];
  if(!record(action))bad('MQ_FIELDS','action','Expected an action record.');
  switch(action.type){
   case 'start':{
    object(action,'action',['type','quest']);const q=ref(quests,action.quest,'action.quest');
    if(!questReady(st,q))bad('MQ_BLOCKED','action.quest','Quest is not available.');
    begin(st,q,notes);break;
   }
   case 'event':{
    object(action,'action',['type','name'],['target','amount']);
    id(action.name,'action.name');if(own(action,'target'))id(action.target,'action.target');
    const amount=own(action,'amount')?integer(action.amount,'action.amount',1,1000000):1;
    const matching=[...quests.values()].filter(q=>q.auto_event===action.name&&questReady(st,q));
    for(const q of matching)begin(st,q,notes);
    // Evaluate all objective eligibility against the same pre-event state.
    const updates=[];
    for(const q of quests.values()){
     if(!own(st.quests,q.id)||st.quests[q.id].status!=='active')continue;
     const s=stage(q,st.quests[q.id].stage);
     for(const o of s.objectives){
      const before=st.quests[q.id].counts[o.id];
      if(before<(o.count??1)&&o.event===action.name&&(!own(o,'target')||action.target===o.target)&&matches(st,o.when))
       updates.push([q,o,Math.min(o.count??1,before+amount)]);
     }
    }
    for(const [q,o,after] of updates){
     st.quests[q.id].counts[o.id]=after;
     notes.push({type:'objective_progress',quest:q.id,objective:o.id,count:after,required:o.count??1});
    }
    // Complete quests in authored order. Newly entered objectives never receive this event twice.
    for(const q of quests.values())if(own(st.quests,q.id)&&st.quests[q.id].status==='active')settle(st,q,notes);
    break;
   }
   case 'open_dialogue':{
    object(action,'action',['type','dialogue']);const d=ref(dialogues,action.dialogue,'action.dialogue');
    if(st.dialogue||!matches(st,d.when))bad('MQ_BLOCKED','action.dialogue','Dialogue is not available.');
    st.dialogue={id:d.id,node:d.start};notes.push({type:'dialogue_opened',dialogue:d.id,node:d.start});break;
   }
   case 'choose':{
    object(action,'action',['type','choice']);id(action.choice,'action.choice');
    if(!st.dialogue)bad('MQ_BLOCKED','action.choice','No active dialogue.');
    const {id:name,node}=st.dialogue;
    const n=dialogueNode(dialogues.get(name),node);
    const c=n.choices.find(c=>c.id===action.choice&&matches(st,c.when));
    if(!c)bad('MQ_BLOCKED','action.choice','Choice is not available.');
    apply(st,c.effects,notes);
    st.dialogue=c.to===null?null:{id:name,node:c.to};
    notes.push({type:'dialogue_choice',dialogue:name,node,choice:c.id,to:c.to});break;
   }
   case 'close_dialogue':{
    object(action,'action',['type']);
    if(!st.dialogue)bad('MQ_BLOCKED','action','No active dialogue.');
    notes.push({type:'dialogue_closed',dialogue:st.dialogue.id});st.dialogue=null;break;
   }
   default:bad('MQ_FIELDS','action.type','Unknown quest action.');
  }
  return {state:st,events:notes};
 }
 function inspect(raw){
  const st=state(raw);
  const journal=[...quests.values()].map(q=>{
   const run=own(st.quests,q.id)?st.quests[q.id]:null;
   return {id:q.id,title:q.title,kind:q.kind,status:run?.status??(questReady(st,q)?'available':'locked'),
     ...(run?.status==='active'?{stage:run.stage,objectives:stage(q,run.stage).objectives.map(o=>({id:o.id,text:o.text,count:run.counts[o.id],required:o.count??1}))}:{})};
  });
  const codex=[...quests.values()].filter(q=>q.codex&&st.quests[q.id]?.status==='complete').map(q=>q.codex);
  let dialogue=null;
  if(st.dialogue){
   const n=dialogueNode(dialogues.get(st.dialogue.id),st.dialogue.node);
   dialogue={...n,choices:n.choices.filter(c=>matches(st,c.when)).map(c=>({id:c.id,text:c.text}))};
  }
  return copy({journal,codex,dialogue});
 }
 return Object.freeze({initial:empty,restore:state,inspect,reduce});
}
const api=Object.freeze({compileQuestGraph,QuestError});
if(typeof module==='object'&&module.exports)module.exports=api;
else root.MossrailQuests=api;
})(globalThis);
