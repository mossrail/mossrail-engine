/* Browser/Node execution of Mossrail's typed gameplay graph v1. */
(function(root){
'use strict';
const own=(obj,key)=>Object.hasOwn(obj,key);
const obj=x=>x!==null&&typeof x==='object'&&!Array.isArray(x)&&(Object.getPrototypeOf(x)===Object.prototype||Object.getPrototypeOf(x)===null);
const pairs=Object.entries;
class GraphError extends Error{
 constructor(code,location,message,context={}){super(message);this.name='GraphError';this.diagnostic={code,location,message,...context}}
}
const fail=(code,loc,msg,extra)=>{throw new GraphError(code,loc,msg,extra)};
const id=(v,loc)=>{if(typeof v!=='string'||!(/^[A-Za-z][A-Za-z0-9_.-]{0,63}$/).test(v)||/\s/.test(v))fail('GRAPH_SCHEMA',loc,'Invalid identifier.');return v};
function map(v,loc,n){if(!obj(v)||Object.keys(v).length>n)fail('GRAPH_SCHEMA',loc,'Expected bounded object.');for(const k of Object.keys(v))id(k,loc);return v}
function exact(v,expected,loc){if(!obj(v)||Object.keys(v).length!==expected.length||!expected.every(k=>own(v,k)))fail('GRAPH_SCHEMA',loc,'Unexpected or missing fields.',{expected:[...expected].sort()})}
const scalarTypes=['bool','int','text'];
function scalar(value,loc,want){
 const actual=typeof value==='boolean'?'bool':typeof value==='number'&&Number.isInteger(value)?'int':typeof value==='string'?'text':null;
 if(!actual||(want&&want!==actual))fail('GRAPH_TYPE',loc,'Scalar type mismatch.',{expected:want??null,actual});
 if(actual==='int'&&(value< -2147483648||value>2147483647))fail('GRAPH_RANGE',loc,'Signed 32-bit integer overflow.');
 if(actual==='text'&&([...value].length>256||/[\ud800-\udfff]/u.test(value)))fail('GRAPH_RANGE',loc,'Expected at most 256 Unicode scalar values.');
 return actual;
}
function signature(v,loc){for(const type of Object.values(map(v,loc,16)))if(!scalarTypes.includes(type))fail('GRAPH_TYPE',loc,'Unknown signal/event field type.');return {...v}}
function expr(data,loc,vars,args,depth=0){
 if(depth>16)fail('GRAPH_LIMIT',loc,'Expression nesting exceeds 16.');
 if(!obj(data)||Object.keys(data).length!==1)fail('GRAPH_SCHEMA',loc,'Expected a single expression operator.');
 const [[op,value]]=pairs(data);
 if(op==='const')return [scalar(value,loc),()=>value];
 if(op==='var'||op==='arg'){
  const key=id(value,loc),types=op==='var'?vars:args;
  if(!own(types,key))fail('GRAPH_REFERENCE',loc,'Unknown variable or event argument.',{name:key});
  return [types[key],op==='var'?s=>s[key]:(_,a)=>a[key]];
 }
 if(op==='not'){
  const [type,f]=expr(value,loc+'/not',vars,args,depth+1);
  if(type!=='bool')fail('GRAPH_TYPE',loc,'not requires bool.');
  return ['bool',(s,a)=>!f(s,a)];
 }
 if(!['and','or','eq','lt','add','sub','mul'].includes(op))fail('GRAPH_OPCODE',loc,'Unknown expression operator.',{operator:op});
 if(!Array.isArray(value)||value.length!==2)fail('GRAPH_SCHEMA',loc,'Expected two operands.');
 const [[left,l],[right,r]]=value.map((v,i)=>expr(v,loc+'/'+i,vars,args,depth+1));
 const want=['and','or'].includes(op)?'bool':'int';
 if(op==='eq'){
  if(left!==right)fail('GRAPH_TYPE',loc,'eq requires identical operand types.');
  return ['bool',(s,a)=>l(s,a)===r(s,a)];
 }
 if(left!==want||right!==want)fail('GRAPH_TYPE',loc,op+' requires '+want+' operands.');
 if(op==='and')return ['bool',(s,a)=>l(s,a)&&r(s,a)];
 if(op==='or')return ['bool',(s,a)=>l(s,a)||r(s,a)];
 if(op==='lt')return ['bool',(s,a)=>l(s,a)<r(s,a)];
 return ['int',(s,a)=>{
  const x=l(s,a),y=r(s,a),out=op==='add'?x+y:op==='sub'?x-y:x*y;
  scalar(out,loc,'int');return out===0?0:out;
 }];
}
function typed(data,loc,vars,args,want){const [type,f]=expr(data,loc,vars,args);
 if(type!==want)fail('GRAPH_TYPE',loc,'Unexpected expression type.',{expected:want,actual:type});return f;}
const ops={branch:['condition','then','else'],jump:['next'],set:['var','value','next'],emit:['signal','payload','next'],stop:[]};
function compile(spec){
 exact(spec,['schema','variables','signals','events'],'/');
 if(spec.schema!==1)fail('GRAPH_SCHEMA','/schema','Expected schema 1.');
 const defaults=Object.create(null), vars=Object.create(null), signals=Object.create(null), events=Object.create(null);
 for(const [key,d] of pairs(map(spec.variables,'/variables',64))){
  const loc='/variables/'+key;exact(d,['type','initial'],loc);
  if(!scalarTypes.includes(d.type))fail('GRAPH_TYPE',loc,'Unknown variable type.');
  vars[key]=scalar(d.initial,loc+'/initial',d.type);defaults[key]=d.initial;
 }
 for(const [key,s] of pairs(map(spec.signals,'/signals',32)))signals[key]=signature(s,'/signals/'+key);
 for(const key of Object.keys(map(spec.events,'/events',32)).sort()){
  const event=spec.events[key],loc='/events/'+key;
  exact(event,['args','entry','nodes'],loc);
  const args=signature(event.args,loc+'/args'),nodes=map(event.nodes,loc+'/nodes',128),entry=id(event.entry,loc+'/entry');
  if(!own(nodes,entry))fail('GRAPH_REFERENCE',loc+'/entry','Unknown entry node.');
  const code=Object.create(null);
  for(const name of Object.keys(nodes).sort()){
   const n=nodes[name], path=loc+'/nodes/'+name,op=obj(n)&&n.op;
   if(typeof op!=='string'||!own(ops,op))fail('GRAPH_OPCODE',path,'Unknown node operation.');
   exact(n,['op',...ops[op]],path);
   const edges=(op==='branch'?['then','else']:op==='stop'?[]:['next']).map(k=>id(n[k],path+'/'+k));
   for(const target of edges)if(!own(nodes,target))fail('GRAPH_REFERENCE',path,'Unknown flow target.',{target});
   let value=null;
   if(op==='branch')value=typed(n.condition,path+'/condition',vars,args,'bool');
   if(op==='set'){
    const v=id(n.var,path+'/var');
    if(!own(vars,v))fail('GRAPH_REFERENCE',path+'/var','Unknown variable.',{name:v});
    value=[v,typed(n.value,path+'/value',vars,args,vars[v])];
   }
   if(op==='emit'){
    const s=id(n.signal,path+'/signal');
    if(!own(signals,s))fail('GRAPH_REFERENCE',path+'/signal','Unknown signal.',{name:s});
    const keys=Object.keys(signals[s]).sort();
    exact(n.payload,keys,path+'/payload');
    value=[s,keys.map(k=>[k,typed(n.payload[k],path+'/payload/'+k,vars,args,signals[s][k])])];
   }
   code[name]={op,value,edges};
  }
  const seen=new Set(),active=new Set(),cycles=new Set();
  function visit(name){
   if(active.has(name))cycles.add(name);
   if(seen.has(name))return;
   seen.add(name);active.add(name);
   for(const next of code[name].edges)visit(next);
   active.delete(name);
  }
  visit(entry);
  if(seen.size!==Object.keys(nodes).length)fail('GRAPH_UNREACHABLE',loc+'/nodes','Unreachable nodes.',{nodes:Object.keys(nodes).filter(n=>!seen.has(n)).sort()});
  if(!Object.values(code).some(n=>n.op==='stop'))fail('GRAPH_NO_EXIT',loc+'/nodes','Event requires a reachable stop.');
  events[key]={args,entry,code,cycles:[...cycles].sort()};
 }
 if(!Object.keys(events).length)fail('GRAPH_SCHEMA','/events','Declare at least one event.');
 function run(inputs,{state=defaults,max_steps=1024,trace_limit=0}={}){
  if(!Number.isInteger(max_steps)||max_steps<1||max_steps>10000)fail('GRAPH_LIMIT','/max_steps','Expected instruction budget 1–10000.');
  if(!Number.isInteger(trace_limit)||trace_limit<0||trace_limit>10000)fail('GRAPH_LIMIT','/trace_limit','Expected trace size 0–10000.');
  if(!Array.isArray(inputs)||inputs.length>128)fail('GRAPH_SCHEMA','/inputs','Expected at most 128 event inputs.');
  exact(state,Object.keys(vars),'/state');
  const current={...state},output=[],trace=[];let steps=0;
  for(const [key,type] of pairs(vars))scalar(current[key],'/state/'+key,type);
  for(let i=0;i<inputs.length;i++){
   const item=inputs[i],loc='/inputs/'+i;
   exact(item,['event','args'],loc);
   const event=id(item.event,loc+'/event');
   if(!own(events,event))fail('GRAPH_REFERENCE',loc+'/event','Unknown input event.');
   const {args,entry,code}=events[event];
   exact(item.args,Object.keys(args),loc+'/args');
   for(const [key,type] of pairs(args))scalar(item.args[key],loc+'/args/'+key,type);
   let node=entry;
   while(true){
    if(steps>=max_steps)fail('GRAPH_BUDGET',loc,'Instruction budget exhausted.',{event,node,steps});
    steps++;
    const {op,value,edges}=code[node], row={step:steps,event_index:i,event,node,op};
    let target=edges[0]??null;
    if(op==='set'){
     const [key,f]=value, before=current[key];current[key]=f(current,item.args);Object.assign(row,{variable:key,before,after:current[key]});
    }else if(op==='branch'){
     row.condition=value(current,item.args);target=edges[row.condition?0:1];
    }else if(op==='emit'){
     const [signal,fields]=value,payload=Object.fromEntries(fields.map(([key,f])=>[key,f(current,item.args)]));
     if(output.length>=256)fail('GRAPH_LIMIT',loc,'Signal budget exhausted.',{event,node,steps});
     output.push({event_index:i,signal,payload});row.signal=signal;
    }
    row.next=target;
    if(trace.length<trace_limit)trace.push(row);
    if(target===null)break;
    node=target;
   }
  }
  return {state:current,signals:output,steps,trace,trace_omitted:steps-trace.length};
 }
 function inspect(){
  return {variables:{...vars},signals:Object.fromEntries(pairs(signals).map(([k,v])=>[k,{...v}])),
   events:Object.fromEntries(pairs(events).map(([k,v])=>[k,{args:{...v.args},entry:v.entry,nodes:Object.keys(v.code).length,cycle_entries:v.cycles.slice()}]))};
 }
 return Object.freeze({initial:()=>({...defaults}),inspect,run});
}
const api=Object.freeze({compile,GraphError});
if(typeof module==='object'&&module.exports)module.exports=api;
else Object.defineProperty(root,'MossrailVisualScript',{value:api});
})(globalThis);
