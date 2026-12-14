/* Tick adapter for the portable C++/WASM host. Events are observations, not JS. */
(function(root){
'use strict';
const isNode=typeof module==='object'&&module.exports;
const graph=isNode?require('../mossrail_visual_script_runtime.js'):root.MossrailVisualScript;
function fault(code,message){const x=new Error(message);x.diagnostic={code,location:'/portable_visual_script',message};throw x;}
function connect(spec,{present=null,maxSteps=1024}={}){
 const g=graph.compile(spec), eventTypes=g.inspect().events;
 // Native events have stable numeric frames and string fields. Unknown events are ignored.
 const bindings={interact:['actor'],coin:['item'],goal:[],dialogue_end:[],step:[]};
 for(const [event,{args}] of Object.entries(eventTypes)){
  const fields=Object.hasOwn(bindings,event)?bindings[event]:null;
  if(!fields||Object.keys(args).length!==1+fields.length||args.frame!=='int'||
      fields.some(k=>args[k]!=='text'))
   fault('GRAPH_NATIVE_BINDING','Unsupported native event signature: '+event);
 }
 let state, lastFrame, signals, delivered;
 function snapshot(){return {state:{...state},last_frame:lastFrame,
    total_signals:delivered,recent_signals:structuredClone(signals)};}
 function render(){if(typeof present==='function')present(snapshot());}
 function reset(){state=g.initial();lastFrame=-1;signals=[];delivered=0;render();}
 function observeFrame(report){
  const {frame,events}=report||{};
  if(!Number.isInteger(frame)||frame!==lastFrame+1||!Array.isArray(events)||events.length>128)
   fault('GRAPH_NATIVE_FRAME','Nonconsecutive or invalid native frame.');
  const eventsIn=[];
  for(const {type,...event} of events){
   if(!Object.hasOwn(eventTypes,type))continue;
   eventsIn.push({event:type,args:Object.fromEntries([['frame',frame],...bindings[type].map(k=>[k,event[k]])])});
  }
  if(eventsIn.length){
   const out=g.run(eventsIn,{state,max_steps:maxSteps});
   state=out.state;
   delivered+=out.signals.length;
   signals=[...signals,...out.signals.map(s=>({...s,frame}))].slice(-32);
  }
  lastFrame=frame;
  if(eventsIn.length)render();
 }
 reset();
 return Object.freeze({reset,observeFrame,inspect:snapshot});
}
const api=Object.freeze({connect});
if(isNode)module.exports=api;
else Object.defineProperty(root,'MossrailPortableVisualScript',{value:api});
})(globalThis);
